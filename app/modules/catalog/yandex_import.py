"""Импорт тарифов Яндекс Маркета для связей товаров."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from app.extensions import db
from app.modules.catalog.integrations import MarketplaceApiError
from app.modules.catalog.integrations.yandex import (
    YANDEX_CATEGORY_CHUNK_SIZE,
    YANDEX_MARKETPLACE_TYPE,
    YANDEX_PAGE_SIZE,
    YandexMarketClient,
)
from app.modules.catalog.models import Marketplace, ProductMarketplace
from app.modules.catalog.ozon_import import ImportResult
from app.modules.catalog.pricing import get_exchange_rate, usd_to_rub
from app.modules.catalog.values import as_decimal

# Маркетплейс Яндекс не найден.
YANDEX_NOT_FOUND: str = "YANDEX_NOT_FOUND"
# Сообщение об ошибке получения данных для расчёта тарифов.
INCOMPLETE_MESSAGE: str = "Ошибка."
# Сообщение об отсутствии товара в ответе Яндекс Маркета.
NOT_FOUND_MESSAGE: str = "Не найдено в Яндекс Маркете"
# Комиссия агента.
AGENCY_COMMISSION_TYPE: str = "AGENCY_COMMISSION"
CENT: Decimal = Decimal("0.01")
DEFAULT_FREQUENCY: str = "DAILY"
DEFAULT_PAYMENT_DELAY_WEEKS: int = 0
DEFAULT_CURRENCY: str = "RUR"


def _positive_decimal(value: object) -> Decimal | None:
    """Приводит значение к `Decimal`; `value: object`; возвращает `Decimal | None`; <=0/ошибка -> `None`."""
    amount = as_decimal(value)
    if amount is None or amount <= 0:
        return None
    return amount


def _as_int(value: object) -> int | None:
    """Приводит значение к `int`; `value: object`; возвращает `int | None`."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _set_yandex_error(link: ProductMarketplace, message: str) -> None:
    """Меняет только `yandex_error`; `link`, `message`; `None`; no-wipe."""
    link.yandex_error = message
    db.session.add(link)


def _merge_result(target: ImportResult, source: ImportResult) -> None:
    """Добавляет счётчики и сообщения; `target`, `source`; возвращает `None`."""
    target.updated_products += source.updated_products
    target.updated_prices += source.updated_prices
    target.updated_commissions += source.updated_commissions
    target.updated_stock += source.updated_stock
    target.not_found += source.not_found
    target.failed += source.failed
    target.skipped += source.skipped
    target.messages.extend(source.messages)


def _sync_yandex_categories(
    client: YandexMarketClient,
    links: list[ProductMarketplace],
    marketplace: Marketplace,
) -> list[ProductMarketplace]:
    """Синхронизирует свежие категории Яндекс; `client`, `links`, `marketplace`; `list[ProductMarketplace]`."""
    business_id = marketplace.yandex_business_id
    if business_id is None or business_id < 1:
        return []

    links_by_offer_id: dict[str, list[ProductMarketplace]] = {}
    for link in links:
        external_offer_id = (link.external_offer_id or "").strip()
        if not external_offer_id or link.product is None:
            continue
        links_by_offer_id.setdefault(external_offer_id, []).append(link)

    offer_ids = sorted(links_by_offer_id)
    category_ready: list[ProductMarketplace] = []
    api_key = (marketplace.api_key or "").strip()

    for start in range(0, len(offer_ids), YANDEX_CATEGORY_CHUNK_SIZE):
        chunk = offer_ids[start:start + YANDEX_CATEGORY_CHUNK_SIZE]
        try:
            offer_mappings = client.fetch_categories(
                offer_ids=chunk,
                business_id=int(business_id),
                api_key=api_key,
            )
        except MarketplaceApiError:
            # Старая products.yandex_category_id не используется как замена свежей категории.
            continue

        for mapping in offer_mappings:
            if not isinstance(mapping, dict):
                continue
            offer = mapping.get("offer")
            if not isinstance(offer, dict):
                continue
            offer_key = str(offer.get("offerId") or "").strip()
            mapping_data = mapping.get("mapping")
            if not isinstance(mapping_data, dict):
                continue
            category_id = _as_int(mapping_data.get("marketCategoryId"))
            if category_id is None or category_id < 1:
                continue
            for link in links_by_offer_id.get(offer_key, []):
                product = link.product
                if product is None:
                    continue
                product.yandex_category_id = category_id
                db.session.add(product)
                category_ready.append(link)

    return category_ready


def _yandex_offer(link: ProductMarketplace, rate: Decimal | None) -> dict | None:
    """Собирает оффер Яндекс; `link`, `rate`; `dict | None`; неполные данные -> `None`."""
    product = link.product
    if product is None:
        return None

    external_offer_id = (link.external_offer_id or "").strip()
    if not external_offer_id:
        return None

    if product.yandex_category_id is None or product.yandex_category_id < 1:
        return None
    category_id = _as_int(product.yandex_category_id)
    if category_id is None:
        return None

    price_yandex = as_decimal(product.price_yandex)
    if price_yandex is None or price_yandex <= 0:
        return None

    if rate is None or rate <= 0:
        return None
    price_rub = usd_to_rub(price_yandex, rate)
    if price_rub is None or price_rub <= 0:
        return None

    weight = _positive_decimal(product.weight)
    length = _positive_decimal(product.length)
    width = _positive_decimal(product.width)
    height = _positive_decimal(product.height)
    if weight is None or length is None or width is None or height is None:
        return None

    return {
        "categoryId": category_id,
        "price": float(price_rub),
        "length": float(length),
        "width": float(width),
        "height": float(height),
        "weight": float(weight),
        "quantity": 1,
    }


def _yandex_amounts(result: dict) -> tuple[Decimal | None, Decimal | None]:
    """Считает `(agency,total)` Яндекс; `result`; `tuple[Decimal | None, Decimal | None]`."""
    tariffs = result.get("tariffs") or []
    if not isinstance(tariffs, list):
        return None, None

    agency_total = Decimal("0")
    total = Decimal("0")
    agency_found = False
    total_found = False

    for tariff in tariffs:
        if not isinstance(tariff, dict):
            continue
        amount = as_decimal(tariff.get("amount"))
        if amount is None:
            continue
        total += amount
        total_found = True
        if tariff.get("type") == AGENCY_COMMISSION_TYPE:
            agency_total += amount
            agency_found = True

    agency = agency_total.quantize(CENT, rounding=ROUND_HALF_UP) if agency_found else None
    total_amount = total.quantize(CENT, rounding=ROUND_HALF_UP) if total_found else None
    return agency, total_amount


def _apply_yandex_result(link: ProductMarketplace, result: dict, now: datetime) -> bool:
    """Сохраняет ответ Яндекс; `link`, `result`, `now`; `bool`; no-wipe; `total` -> `yandex_error=None`."""
    agency, total = _yandex_amounts(result)
    link.yandex_data = result
    link.yandex_agency_commission = agency
    link.yandex_total_tariffs = total
    link.yandex_updated_at = now
    db.session.add(link)

    if total is not None and total.is_finite():
        link.yandex_error = None
        return True
    _set_yandex_error(link, INCOMPLETE_MESSAGE)
    return False


def import_yandex_data(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет данные Яндекс; `marketplace_id`; `ImportResult`; свежие категории, no-wipe."""
    result = ImportResult()

    query = Marketplace.query.filter_by(marketplace_type=YANDEX_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append(YANDEX_NOT_FOUND)
        return result

    client = YandexMarketClient()

    for marketplace in marketplaces:
        api_key = (marketplace.api_key or "").strip()
        if not api_key:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнен api_key.")
            continue

        if marketplace.yandex_campaign_id is None or marketplace.yandex_campaign_id < 1:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: неверный yandex_campaign_id.")
            continue

        campaign_id = int(marketplace.yandex_campaign_id)
        if marketplace.yandex_business_id is None or marketplace.yandex_business_id < 1:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: неверный yandex_business_id.")
            continue

        frequency = marketplace.yandex_frequency or DEFAULT_FREQUENCY
        payment_delay_weeks = marketplace.yandex_payment_delay_weeks or DEFAULT_PAYMENT_DELAY_WEEKS
        currency = marketplace.yandex_currency or DEFAULT_CURRENCY

        links = (
            ProductMarketplace.query.filter(ProductMarketplace.marketplace_id == marketplace.id)
            .order_by(ProductMarketplace.product_id)
            .all()
        )
        if not links:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: нет связанных товаров.")
            continue

        # Свежие products.yandex_category_id сохраняются и фиксируются до запроса комиссий.
        category_ready = _sync_yandex_categories(client, links, marketplace)
        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения категорий: {error}")
            continue

        rate = get_exchange_rate()
        ready_ids = {id(link) for link in category_ready}
        offers: list[tuple[ProductMarketplace, dict]] = []
        for link in links:
            if id(link) not in ready_ids:
                _set_yandex_error(link, INCOMPLETE_MESSAGE)
                result.skipped += 1
                result.messages.append(INCOMPLETE_MESSAGE)
                continue

        for link in category_ready:
            offer = _yandex_offer(link, rate)
            if offer is None:
                _set_yandex_error(link, INCOMPLETE_MESSAGE)
                result.skipped += 1
                result.messages.append(INCOMPLETE_MESSAGE)
                continue
            offers.append((link, offer))

        for start in range(0, len(offers), YANDEX_PAGE_SIZE):
            chunk = offers[start:start + YANDEX_PAGE_SIZE]
            offers_for_api = [offer for _, offer in chunk]

            try:
                raw_results = client.fetch_tariffs(
                    offers=offers_for_api,
                    campaign_id=campaign_id,
                    api_key=api_key,
                    frequency=frequency,
                    payment_delay_weeks=payment_delay_weeks,
                    currency=currency,
                )
            except MarketplaceApiError as error:
                message = str(error)
                result.failed += len(chunk)
                result.messages.append(f"«{marketplace.name}»: {message}")
                for link, _offer in chunk:
                    _set_yandex_error(link, message)
                continue

            now = datetime.now(timezone.utc)
            for index, (link, _offer) in enumerate(chunk):
                if index >= len(raw_results):
                    _set_yandex_error(link, NOT_FOUND_MESSAGE)
                    result.not_found += 1
                    result.messages.append(NOT_FOUND_MESSAGE)
                    continue
                # Товар применён; цену и комиссию считаем отдельно (симметрично Ozon).
                result.updated_products += 1
                # `_apply_yandex_result` проверяет, что `_yandex_offer` передал валидную цену `price_yandex`.
                result.updated_prices += 1
                commission_received = _apply_yandex_result(link, raw_results[index], now)
                if commission_received:
                    result.updated_commissions += 1
                else:
                    result.failed += 1
                    result.messages.append(INCOMPLETE_MESSAGE)

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения: {error}")

    return result


def _apply_yandex_stock(link: ProductMarketplace, stock: int | None) -> None:
    """Меняет только `yandex_stock`; `link`, `stock`; `None`; `stock=None` разрешён."""
    link.yandex_stock = stock
    db.session.add(link)


def import_yandex_stock(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет остатки Яндекс; `marketplace_id`; `ImportResult`; partial updates."""
    result = ImportResult()
    query = Marketplace.query.filter_by(marketplace_type=YANDEX_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append(YANDEX_NOT_FOUND)
        return result

    client = YandexMarketClient()
    for marketplace in marketplaces:
        api_key = (marketplace.api_key or "").strip()
        if not api_key:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнен api_key.")
            continue
        if marketplace.yandex_campaign_id is None or marketplace.yandex_campaign_id < 1:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: неверный yandex_campaign_id.")
            continue
        if marketplace.yandex_business_id is None or marketplace.yandex_business_id < 1:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: неверный yandex_business_id.")
            continue

        links = ProductMarketplace.query.filter(
            ProductMarketplace.marketplace_id == marketplace.id,
            ProductMarketplace.external_offer_id.isnot(None),
            ProductMarketplace.external_offer_id != "",
        ).all()
        if not links:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнены offer_id у товаров.")
            continue

        offers = sorted({
            str(link.external_offer_id or "").strip()
            for link in links
            if str(link.external_offer_id or "").strip()
        })
        by_offer: dict[str, list[ProductMarketplace]] = {}
        for link in links:
            offer_id = str(link.external_offer_id or "").strip()
            if offer_id:
                by_offer.setdefault(offer_id, []).append(link)

        try:
            stocks = client.fetch_stocks(
                offer_ids=offers,
                campaign_id=int(marketplace.yandex_campaign_id),
                api_key=api_key,
            )
        except MarketplaceApiError as error:
            message = str(error)
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: {message}")
            for link in links:
                _set_yandex_error(link, message)
            try:
                db.session.commit()
            except Exception as commit_error:
                db.session.rollback()
                result.failed += len(links)
                result.messages.append(f"«{marketplace.name}»: ошибка сохранения ошибки: {commit_error}")
            continue

        for offer in offers:
            value = stocks.get(offer)
            for link in by_offer.get(offer, []):
                _apply_yandex_stock(link, value)
                result.updated_stock += 1
                if value is None:
                    result.not_found += 1
                    result.messages.append(NOT_FOUND_MESSAGE)

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения остатков: {error}")

    return result
