"""Импорт цен, комиссий и других данных из Ozon Seller API."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from app.extensions import db
from app.modules.catalog.integrations import (
    OZON_MARKETPLACE_TYPE,
    MarketplaceApiError,
    MarketplaceCredentials,
    get_client,
)
from app.modules.catalog.models import Marketplace, ProductMarketplace
from app.modules.catalog.values import as_decimal

# Поля ответа commissions храним отдельными колонками: по ним удобно
# фильтровать и сортировать товары. Остальные поля остаются в ozon_data.
PERCENT_FIELDS = {
    "sales_percent_fbo": "commission_fbo",
    "sales_percent_fbs": "commission_fbs",
    "sales_percent_fbp": "commission_fbp",
    "sales_percent_rfbs": "commission_rfbs",
}
OFFER_CHUNK_SIZE = 1000

# Сообщение, если от Ozon не получены цена или комиссия (как INCOMPLETE_MESSAGE у Яндекса).
OZON_INCOMPLETE_MESSAGE = "Ошибка."


@dataclass
class ImportResult:
    """Счётчики импорта для отображения пользователю.

    Отдельно считаем товары, цены, комиссии и остатки; ошибки `failed` («ошибка»)
    и `not_found` («не найдено») — отдельно; `skipped` — пропущено.
    """

    updated_products: int = 0
    updated_prices: int = 0
    updated_commissions: int = 0
    updated_stock: int = 0
    not_found: int = 0
    failed: int = 0
    skipped: int = 0
    messages: list[str] = field(default_factory=list)

    def summary(self) -> str:
        """Формирует краткий текст результата; аргументы нет; возвращает `str`."""
        text = (
            f"Обновлено товаров: {self.updated_products}, цен: {self.updated_prices}, "
            f"комиссий: {self.updated_commissions}, остатков: {self.updated_stock}, "
            f"не найдено: {self.not_found}, ошибок: {self.failed}, пропущено: {self.skipped}."
        )
        if self.messages:
            text += " " + " ".join(self.messages[:5])
        return text


def _as_percent(value) -> Decimal | None:
    """Переводит процент Ozon в долю; `value`; возвращает `Decimal | None`."""
    amount = as_decimal(value)
    return amount / Decimal(100) if amount is not None else None


def _as_int(value) -> int | None:
    """Преобразует значение в `int`; `value`; возвращает `int | None`."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _ozon_link_complete(link: ProductMarketplace) -> bool:
    """Проверяет цену и комиссию Ozon; `link`; возвращает `bool`; `ozon_price>0`, `commission_fbs` конечны, 0 допустим."""
    price = link.ozon_price
    has_price = price is not None and price.is_finite() and price > 0
    has_commission = link.commission_fbs is not None and link.commission_fbs.is_finite()
    return has_price and has_commission


def _apply_item(link: ProductMarketplace, item: dict, now: datetime) -> None:
    """Сохраняет ответ Ozon; `link`, `item`, `now`; возвращает `None`; некорректное игнорируется, no-wipe."""
    link.ozon_data = item
    link.ozon_product_id = _as_int(item.get("product_id"))

    price_obj = item.get("price")
    price_obj = price_obj if isinstance(price_obj, dict) else {}
    link.ozon_price = as_decimal(price_obj.get("price"))

    commissions = item.get("commissions")
    commissions = commissions if isinstance(commissions, dict) else {}
    for source, target in PERCENT_FIELDS.items():
        setattr(link, target, _as_percent(commissions.get(source)))

    link.ozon_updated_at = now

    if _ozon_link_complete(link):
        link.ozon_error = None
    else:
        link.ozon_error = OZON_INCOMPLETE_MESSAGE


def import_ozon_data(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет данные Ozon; `marketplace_id`; возвращает `ImportResult`; при API-ошибке no-wipe `ozon_error`."""
    result = ImportResult()

    query = Marketplace.query.filter_by(marketplace_type=OZON_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append("Магазинов типа «Озон» не найдено.")
        return result

    for marketplace in marketplaces:
        if not marketplace.client_id or not marketplace.api_key:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: не заполнены Client-Id или Api-Key."
            )
            continue

        client = get_client(marketplace.marketplace_type)
        if client is None:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: нет клиента для API этого типа."
            )
            continue

        links = ProductMarketplace.query.filter(
            ProductMarketplace.marketplace_id == marketplace.id,
            ProductMarketplace.external_offer_id.isnot(None),
            ProductMarketplace.external_offer_id != "",
        ).all()
        if not links:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: не заполнены offer_id у товаров."
            )
            continue

        by_offer: dict[str, list[ProductMarketplace]] = {}
        for link in links:
            offer_id = str(link.external_offer_id).strip()
            by_offer.setdefault(offer_id, []).append(link)
        offers = list(by_offer)

        credentials = MarketplaceCredentials(
            client_id=marketplace.client_id,
            api_key=marketplace.api_key,
        )
        for start in range(0, len(offers), OFFER_CHUNK_SIZE):
            chunk = offers[start:start + OFFER_CHUNK_SIZE]
            try:
                items = client.fetch_items(chunk, credentials)
            except MarketplaceApiError as error:
                result.failed += sum(len(by_offer[offer]) for offer in chunk)
                result.messages.append(f"«{marketplace.name}»: {error}")
                for offer in chunk:
                    for link in by_offer[offer]:
                        link.ozon_error = str(error)
                continue

            # Рассчитываем процент эквайринга из первого найденного товара
            if items and marketplace.acquiring_percent is None:
                for item in items.values():
                    acquiring = as_decimal(item.get("acquiring"))
                    price = as_decimal((item.get("price") or {}).get("price"))
                    if acquiring is not None and price and price != 0:
                        marketplace.acquiring_percent = (acquiring / price).quantize(Decimal("0.0001"))
                    break

            now = datetime.now(timezone.utc)
            for offer in chunk:
                item = items.get(offer)
                targets = by_offer[offer]
                if item is None:
                    for link in targets:
                        link.ozon_error = "Не найдено в Ozon"
                        result.not_found += 1
                    continue
                for link in targets:
                    try:
                        _apply_item(link, item, now)
                    except (AttributeError, TypeError, ValueError) as error:
                        # Техническая ошибка разбора ответа Ozon — не валим всю операцию.
                        link.ozon_error = str(error) or OZON_INCOMPLETE_MESSAGE
                        result.failed += 1
                        result.messages.append(f"«{marketplace.name}»: {OZON_INCOMPLETE_MESSAGE}")
                        continue
                    # Товар применён; цену и комиссию считаем отдельно.
                    result.updated_products += 1
                    if link.ozon_price is not None and link.ozon_price.is_finite() and link.ozon_price > 0:
                        result.updated_prices += 1
                    if link.commission_fbs is not None and link.commission_fbs.is_finite():
                        result.updated_commissions += 1
                    if not _ozon_link_complete(link):
                        # Не получена цена или комиссия — «Ошибка.» (как у Яндекса).
                        result.failed += 1
                        result.messages.append(OZON_INCOMPLETE_MESSAGE)

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения: {error}")

    return result


def import_ozon_stock(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет остатки FBS Ozon; `marketplace_id`; возвращает `ImportResult`; no-wipe `ozon_error`."""
    result = ImportResult()

    query = Marketplace.query.filter_by(marketplace_type=OZON_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append("Магазинов типа «Озон» не найдено.")
        return result

    for marketplace in marketplaces:
        if not marketplace.client_id or not marketplace.api_key:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: не заполнены Client-Id или Api-Key."
            )
            continue

        client = get_client(marketplace.marketplace_type)
        if client is None:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: нет клиента для API этого типа."
            )
            continue

        links = ProductMarketplace.query.filter(
            ProductMarketplace.marketplace_id == marketplace.id,
            ProductMarketplace.external_offer_id.isnot(None),
            ProductMarketplace.external_offer_id != "",
        ).all()
        if not links:
            result.skipped += 1
            result.messages.append(
                f"«{marketplace.name}»: не заполнены offer_id у товаров."
            )
            continue

        by_offer: dict[str, list[ProductMarketplace]] = {}
        for link in links:
            offer_id = str(link.external_offer_id).strip()
            by_offer.setdefault(offer_id, []).append(link)
        offers = list(by_offer)

        credentials = MarketplaceCredentials(
            client_id=marketplace.client_id,
            api_key=marketplace.api_key,
        )
        for start in range(0, len(offers), OFFER_CHUNK_SIZE):
            chunk = offers[start:start + OFFER_CHUNK_SIZE]
            try:
                stocks = client.fetch_fbs_stocks(chunk, credentials)
            except MarketplaceApiError as error:
                result.failed += sum(len(by_offer[offer]) for offer in chunk)
                result.messages.append(f"«{marketplace.name}»: {error}")
                for offer in chunk:
                    for link in by_offer[offer]:
                        link.ozon_error = str(error)
                continue

            for offer in chunk:
                targets = by_offer[offer]
                value = stocks.get(offer)
                for link in targets:
                    link.ozon_fbs_stock = value
                    # Остаток обновляем всегда; ozon_error не стираем (no-wipe, как у Яндекса).
                    if not _ozon_link_complete(link) and not link.ozon_error:
                        link.ozon_error = OZON_INCOMPLETE_MESSAGE
                    result.updated_stock += 1

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения: {error}")

    return result
