"""Генерация отчётов в формате xlsx."""

import os
from datetime import datetime
from uuid import uuid4
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.worksheet import Worksheet

from app.modules.catalog.commission import FBS_MAX_FIELDS, FBS_MIN_FIELDS, _sum_commissions
from app.modules.catalog.integrations import OZON_MARKETPLACE_TYPE
from app.modules.catalog.integrations.wb import WB_MARKETPLACE_TYPES
from app.modules.catalog.integrations.yandex import YANDEX_MARKETPLACE_TYPE
from app.modules.catalog.models import Marketplace, Product, ProductMarketplace
from app.modules.catalog.pricing import get_exchange_rate, rub_to_usd, usd_to_rub
from app.modules.catalog.values import as_decimal
from app.modules.reports.registry import ReportDefinition, register_report


REPORTS_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "instance", "reports"
)

# Статусы размещения, попадающие в отчёт.
REPORT_STATUSES: tuple[str, ...] = ("v", "o", "p")

# Подписи статусов размещения для колонки «статус размещения».
STATUS_LABELS: dict[str, str] = {
    "v": "Размещён",
    "o": "На модерации",
    "p": "В плане",
}

# Заголовки 19 колонок отчёта в заданном порядке.
REPORT_HEADERS: list[str] = [
    "id",
    "marketplace_id",
    "kb",
    "Название",
    "Категория",
    "Статус",
    "Входная цена, $",
    "Цена продажи, $",
    "Комиссия min, $",
    "Комиссия max, $",
    "Наценка FBS (min), %",
    "Наценка FBS (max), %",
    "Остаток FBS",
    "Остаток на складе",
    "Новая цена",
    "Комиссия MIN (новая)",
    "Комиссия MAX (новая)",
    "Наценка min (новая), %",
    "Наценка max (новая), %",
]

# Выравнивание по центру для ячеек начиная с 4-й колонки.
CENTER = Alignment(horizontal="center")

# Недопустимые в имени листа Excel символы.
_INVALID_SHEET_CHARS = str.maketrans({char: " " for char in r"\/?*[]:"})


def _ensure_reports_dir() -> str:
    """Создаёт папку для отчётов, если её нет; аргументы нет; возвращает `str`."""
    path = os.path.abspath(REPORTS_DIR)
    os.makedirs(path, exist_ok=True)
    return path


def _sheet_name(name: str, used: set[str]) -> str:
    """Чистит и уникализирует имя листа; `name: str`, `used: set[str]`; возвращает `str`."""
    cleaned = (name or "Магазин").translate(_INVALID_SHEET_CHARS).strip() or "Магазин"
    cleaned = cleaned[:31]
    base = cleaned
    counter = 2
    while cleaned.lower() in used:
        suffix = f" {counter}"
        cleaned = base[:31 - len(suffix)] + suffix
        counter += 1
    used.add(cleaned.lower())
    return cleaned


def _fmt(value: Decimal) -> str:
    """Форматирует Decimal для вставки в Excel-формулу; `value: Decimal`; возвращает `str`."""
    return format(value.normalize(), "f")


def _fbs_stock(link: ProductMarketplace) -> int | None:
    """Остаток FBS по типу магазина; `link: ProductMarketplace`; возвращает `int | None`."""
    marketplace_type = link.marketplace.marketplace_type if link.marketplace else ""
    if marketplace_type == OZON_MARKETPLACE_TYPE:
        return link.ozon_fbs_stock
    if marketplace_type in WB_MARKETPLACE_TYPES:
        return link.wb_stock
    if marketplace_type == YANDEX_MARKETPLACE_TYPE:
        return link.yandex_stock
    return None


def _warehouse_total(product: Product) -> int:
    """Сумма остатков товара по всем складам (из примитивов); `product: Product`; возвращает `int`."""
    return (
        product.stock_spb_tp
        + product.stock_msk
        + product.stock_spb_osh
        + product.stock_spb_svh
        + product.stock_spb_bsho
    )


def _commission_formulas(link: ProductMarketplace, row: int, rate: Decimal | None) -> tuple[str | None, str | None]:
    """Строит Excel-формулы Комиссия MIN/MAX от «новая цена»; `link`, `row`, `rate`; `tuple[str|None, str|None]`."""
    marketplace_type = link.marketplace.marketplace_type if link.marketplace else ""
    # Без курса комиссию в $ не посчитать.
    if rate is None or rate == 0:
        return None, None
    # Комиссия текущей цены не считается приложением — параметры формулы неполны.
    if link.fbs_commission_min is None or link.fbs_commission_max is None:
        return None, None

    ref = f"O{row}"

    if marketplace_type == OZON_MARKETPLACE_TYPE:
        # комиссия_usd = O*доля_эквайринга + O*процент_продажи + логистика_usd
        ozon_data = link.ozon_data or {}
        sales_percent = as_decimal(link.commission_fbs)
        acquiring = as_decimal(ozon_data.get("acquiring"))
        price_usd = link.price_for_marketplace()
        price_rub = usd_to_rub(price_usd, rate)
        logistics_min = _sum_commissions(ozon_data, FBS_MIN_FIELDS)
        logistics_max = _sum_commissions(ozon_data, FBS_MAX_FIELDS)
        if (
            sales_percent is None
            or acquiring is None
            or price_rub is None
            or price_rub == 0
            or logistics_min is None
            or logistics_max is None
        ):
            return None, None
        # Доля эквайринга от цены; масштабируется с ценой. Валюта сокращается.
        acquiring_percent = acquiring / price_rub
        logistics_min_usd = logistics_min / rate
        logistics_max_usd = logistics_max / rate
        slope = acquiring_percent + sales_percent
        min_formula = f"={ref}*{_fmt(slope)}+{_fmt(logistics_min_usd)}"
        max_formula = f"={ref}*{_fmt(slope)}+{_fmt(logistics_max_usd)}"
        return min_formula, max_formula

    if marketplace_type in WB_MARKETPLACE_TYPES:
        # комиссия_usd = O*процент_WB/100; min=max; курс сокращается.
        wb_percent = as_decimal(link.wb_commission_percent)
        if wb_percent is None:
            return None, None
        formula = f"={ref}*{_fmt(wb_percent)}/100"
        return formula, formula

    if marketplace_type == YANDEX_MARKETPLACE_TYPE:
        # комиссия_usd = тарифы_Яндекс/курс; константа, не зависит от цены; min=max.
        total = as_decimal(link.yandex_total_tariffs)
        if total is None:
            return None, None
        total_usd = total / rate
        formula = f"={_fmt(total_usd)}"
        return formula, formula

    # Прочие типы магазинов комиссия не считается.
    return None, None


def _marketplace_links(marketplace_id: int, category_id: int | None) -> list[ProductMarketplace]:
    """Связи магазина с товарами статуса v/o/p; `marketplace_id`, `category_id`; `list[ProductMarketplace]`."""
    query = (
        ProductMarketplace.query
        .join(Product, ProductMarketplace.product_id == Product.id)
        .filter(ProductMarketplace.marketplace_id == marketplace_id)
        .filter(ProductMarketplace.status.in_(REPORT_STATUSES))
    )
    if category_id:
        query = query.filter(Product.category_id == category_id)
    return query.order_by(Product.id).all()


def _fill_sheet(ws: Worksheet, links: list[ProductMarketplace], rate: Decimal | None) -> None:
    """Заполняет лист заголовками и строками товаров; `ws`, `links`, `rate`; `None`."""
    # Заголовок
    for col, header in enumerate(REPORT_HEADERS, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="D9E2F3", end_color="D9E2F3", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    for row_idx, link in enumerate(links, 2):
        product = link.product
        cost_price = product.cost_price
        price = link.price_for_marketplace()
        commission_min = rub_to_usd(link.fbs_commission_min, rate)
        commission_max = rub_to_usd(link.fbs_commission_max, rate)
        stock = _fbs_stock(link)

        values = [
            product.id,
            link.marketplace_id,
            product.sku or "",
            product.name,
            product.category.name if product.category else "",
            STATUS_LABELS.get(link.status, link.status),
            float(cost_price) if cost_price is not None else None,
            float(price) if price is not None else None,
            float(commission_min) if commission_min is not None else None,
            float(commission_max) if commission_max is not None else None,
            # K=11/L=12 min/max наценка FBS, % = (цена-вход-комиссия)/вход*100; «Ошибка 0» при нулевом входе; G=7,H=8,I=9,J=10.
            f'=IF(G{row_idx}=0,"Ошибка 0",ROUND((H{row_idx}-G{row_idx}-J{row_idx})/G{row_idx}*100,2))',
            f'=IF(G{row_idx}=0,"Ошибка 0",ROUND((H{row_idx}-G{row_idx}-I{row_idx})/G{row_idx}*100,2))',
            stock if stock is not None else None,
            _warehouse_total(product),
            None,  # «новая цена» — пусто для заполнения
        ]
        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            if col >= 4:
                cell.alignment = CENTER

        # P=16 «Комиссия MIN», Q=17 «Комиссия MAX» — формулы от «новая цена» (O).
        min_formula, max_formula = _commission_formulas(link, row_idx, rate)
        ws.cell(row=row_idx, column=16, value=min_formula).alignment = CENTER
        ws.cell(row=row_idx, column=17, value=max_formula).alignment = CENTER

        # R=18/S=19 наценка FBS, % от входной цены (G), пересчёт от «новая цена» (O) + комиссия (P/Q).
        # min↔Комиссия MAX(Q), max↔Комиссия MIN(P); «Ошибка 0» при нулевой/пустой входной цене.
        ws.cell(row=row_idx, column=18, value=f'=IF(G{row_idx}=0,"Ошибка 0",ROUND((O{row_idx}-G{row_idx}-Q{row_idx})/G{row_idx}*100,2))').alignment = CENTER
        ws.cell(row=row_idx, column=19, value=f'=IF(G{row_idx}=0,"Ошибка 0",ROUND((O{row_idx}-G{row_idx}-P{row_idx})/G{row_idx}*100,2))').alignment = CENTER

    # Скрытый столбец маркетплейса (id) для импорта цен
    ws.column_dimensions["B"].hidden = True

    # Автоширина колонок
    for col in range(1, len(REPORT_HEADERS) + 1):
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = 16

    # Фильтрация по всем столбцам (Excel autofilter)
    last_col_letter = ws.cell(row=1, column=len(REPORT_HEADERS)).column_letter
    ws.auto_filter.ref = f"A1:{last_col_letter}{ws.max_row}"


def generate_catalog_report(filters: dict) -> str:
    """Генерирует xlsx-отчёт по каталогу: лист на маркетплейс, `filters`; `str` путь;`OSError`"""
    category_id = filters.get("category_id")
    rate = get_exchange_rate()

    wb = Workbook()
    wb.remove(wb.active)
    used_names: set[str] = set()

    marketplaces = Marketplace.query.order_by(Marketplace.name).all()
    for marketplace in marketplaces:
        links = _marketplace_links(marketplace.id, category_id)
        if not links:
            continue
        sheet_title = marketplace.short_name or marketplace.name
        ws = wb.create_sheet(_sheet_name(sheet_title, used_names))
        _fill_sheet(ws, links, rate)

    # Нет товаров ни по одному магазину — пустой лист с заголовками, отчёт сохраняется.
    if not wb.worksheets:
        ws = wb.create_sheet(_sheet_name("Товары", used_names))
        _fill_sheet(ws, [], rate)

    reports_dir = _ensure_reports_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"report_catalog_{timestamp}_{uuid4().hex}.xlsx"
    file_path = os.path.join(reports_dir, filename)
    wb.save(file_path)
    return file_path


# Регистрация отчёта
register_report(
    ReportDefinition(
        key="catalog",
        title="Выгрузка комиссий",
        description="Лист на каждый магазин: товары со статусом Размещён/На модерации/В плане",
        generator=generate_catalog_report,
    )
)
