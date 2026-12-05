"""Импорт комиссий и остатков Wildberries для связей товаров."""

from datetime import datetime, timezone
from decimal import Decimal

from app.extensions import db
from app.modules.catalog.integrations import MarketplaceApiError
from app.modules.catalog.integrations.wb import WB_MARKETPLACE_TYPE, WildberriesMarketClient
from app.modules.catalog.models import Marketplace, Product, ProductMarketplace
from app.modules.catalog.ozon_import import ImportResult
from app.modules.catalog.values import as_decimal

# Маркетплейс Wildberries не найден.
WB_NOT_FOUND: str = "WB_NOT_FOUND"
# Сообщение об ошибке получения данных для комиссии WB.
WB_INCOMPLETE_MESSAGE: str = "Ошибка."
# Сообщение об отсутствии товара/категории в ответе Wildberries.
WB_NOT_FOUND_MESSAGE: str = "Не найдено в WB"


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


def _set_wb_error(link: ProductMarketplace, message: str) -> None:
    """Меняет только `wb_error`; `link`, `message`; возвращает `None`."""
    link.wb_error = message
    db.session.add(link)


def _as_int(value: object) -> int | None:
    """Приводит значение к `int`; `value: object`; возвращает `int | None`; bool/пусто/ошибка -> `None`."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _wb_commission_percent(result: dict, subject_id: int, selling_program: str) -> Decimal | None:
    """Возвращает комиссию WB; `result`, `subject_id`, `selling_program`; `Decimal | None`."""
    if _as_int(result.get("subjectID")) != subject_id:
        return None
    key = "paidStorageKgvp" if selling_program == "FBW" else "kgvpMarketplace"
    percent = as_decimal(result.get(key))
    if percent is None or not percent.is_finite() or percent < 0:
        return None
    return percent


def _apply_wb_result(link: ProductMarketplace, result: dict, now: datetime, selling_program: str) -> bool:
    """Сохраняет комиссию WB; `link`, `result`, `now`, `selling_program`; `bool`; no-wipe."""
    subject_id = _as_int(link.product.wb_subject_id) if link.product is not None else None
    percent = _wb_commission_percent(result, subject_id, selling_program) if subject_id is not None else None

    link.wb_data = result
    link.wb_updated_at = now
    # no-wipe: пустой ответ не стирает предыдущий процент комиссии.
    if percent is not None:
        link.wb_commission_percent = percent
    db.session.add(link)

    if percent is not None:
        link.wb_error = None
        return True
    _set_wb_error(link, WB_INCOMPLETE_MESSAGE)
    return False


def import_wb_data(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет комиссии WB; `marketplace_id`; возвращает `ImportResult`; no-wipe."""
    result = ImportResult()
    query = Marketplace.query.filter(Marketplace.marketplace_type == WB_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append(WB_NOT_FOUND)
        return result

    client = WildberriesMarketClient()
    for marketplace in marketplaces:
        api_key = (marketplace.api_key or "").strip()
        if not api_key:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнен api_key.")
            continue

        links = ProductMarketplace.query.filter(ProductMarketplace.marketplace_id == marketplace.id).order_by(ProductMarketplace.product_id).all()
        if not links:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: нет связанных товаров.")
            continue

        selling_program = marketplace.wb_selling_program or "FBS"
        locale = marketplace.wb_locale or "ru"
        try:
            report = client.fetch_commission(api_key=api_key, locale=locale)
        except MarketplaceApiError as error:
            message = str(error)
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: {message}")
            for link in links:
                _set_wb_error(link, message)
            try:
                db.session.commit()
            except Exception as commit_error:
                db.session.rollback()
                result.failed += len(links)
                result.messages.append(f"«{marketplace.name}»: ошибка сохранения ошибки: {commit_error}")
            continue

        report_by_subject: dict[int, dict] = {}
        for item in report:
            subject_id = _as_int(item.get("subjectID"))
            if subject_id is not None:
                report_by_subject[subject_id] = item

        now = datetime.now(timezone.utc)
        for link in links:
            product = link.product
            subject_id = _as_int(product.wb_subject_id) if product is not None else None
            if subject_id is None:
                _set_wb_error(link, WB_INCOMPLETE_MESSAGE)
                result.skipped += 1
                result.messages.append(WB_INCOMPLETE_MESSAGE)
                continue

            item = report_by_subject.get(subject_id)
            if item is None:
                _set_wb_error(link, WB_NOT_FOUND_MESSAGE)
                result.not_found += 1
                result.messages.append(WB_NOT_FOUND_MESSAGE)
                continue

            commission_received = _apply_wb_result(link, item, now, selling_program)
            result.updated_products += 1
            if commission_received:
                result.updated_commissions += 1
            else:
                result.failed += 1
                result.messages.append(WB_INCOMPLETE_MESSAGE)

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения: {error}")

    return result


def _apply_wb_stock(link: ProductMarketplace, stock: int | None) -> None:
    """Меняет только `wb_stock`; `link`, `stock`; `None`; `stock=None` no-wipe."""
    # no-wipe: отсутствие данных в ответе не сбрасывает `wb_stock`.
    if stock is None:
        return
    link.wb_stock = stock
    db.session.add(link)


def import_wb_stock(marketplace_id: int | None = None) -> ImportResult:
    """Обновляет остатки WB; `marketplace_id`; возвращает `ImportResult`; no-wipe."""
    result = ImportResult()
    query = Marketplace.query.filter(Marketplace.marketplace_type == WB_MARKETPLACE_TYPE)
    if marketplace_id is not None:
        query = query.filter(Marketplace.id == marketplace_id)
    marketplaces = query.order_by(Marketplace.id).all()

    if not marketplaces:
        result.messages.append(WB_NOT_FOUND)
        return result

    client = WildberriesMarketClient()
    for marketplace in marketplaces:
        api_key = (marketplace.api_key or "").strip()
        if not api_key:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнен api_key.")
            continue
        if marketplace.wb_warehouse_id is None or marketplace.wb_warehouse_id < 1:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: неверный wb_warehouse_id.")
            continue

        links = (
            ProductMarketplace.query
            .join(Product, ProductMarketplace.product_id == Product.id)
            .filter(
                ProductMarketplace.marketplace_id == marketplace.id,
                Product.wb_chrt_id.isnot(None),
            )
            .all()
        )
        if not links:
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: не заполнены chrtId у товаров.")
            continue

        chrt_ids = sorted({
            int(link.product.wb_chrt_id)
            for link in links
            if link.product is not None and link.product.wb_chrt_id is not None and int(link.product.wb_chrt_id) >= 1
        })
        by_chrt_id: dict[int, list[ProductMarketplace]] = {}
        for link in links:
            chrt_id = _as_int(link.product.wb_chrt_id if link.product is not None else None)
            if chrt_id is not None and chrt_id >= 1:
                by_chrt_id.setdefault(chrt_id, []).append(link)

        try:
            stocks = client.fetch_stocks(chrt_ids=chrt_ids, warehouse_id=int(marketplace.wb_warehouse_id), api_key=api_key)
        except MarketplaceApiError as error:
            message = str(error)
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: {message}")
            for link in links:
                _set_wb_error(link, message)
            try:
                db.session.commit()
            except Exception as commit_error:
                db.session.rollback()
                result.failed += len(links)
                result.messages.append(f"«{marketplace.name}»: ошибка сохранения ошибки: {commit_error}")
            continue

        for chrt_id in chrt_ids:
            value = stocks.get(chrt_id)
            for link in by_chrt_id.get(chrt_id, []):
                _apply_wb_stock(link, value)
                if value is None:
                    result.not_found += 1
                    result.messages.append(WB_NOT_FOUND_MESSAGE)
                else:
                    result.updated_stock += 1

        try:
            db.session.commit()
        except Exception as error:
            db.session.rollback()
            result.failed += len(links)
            result.messages.append(f"«{marketplace.name}»: ошибка сохранения остатков: {error}")

    return result
