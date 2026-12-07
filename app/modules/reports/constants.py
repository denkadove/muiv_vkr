"""Константы модуля отчётов."""

from typing import Final

from openpyxl.styles import Alignment

# Ключ зарегистрированного отчёта `catalog`.
REPORT_KEY_CATALOG: Final[str] = "catalog"
# Человекочитаемое название отчёта.
REPORT_TITLE_CATALOG: Final[str] = "Выгрузка комиссий"
# Описание отчёта `catalog`.
REPORT_DESCRIPTION_CATALOG: Final[str] = (
    "Лист на каждый магазин: товары со статусом Размещён/На модерации/В плане"
)
# Префикс имени xlsx-файла `catalog`.
REPORT_FILE_PREFIX: Final[str] = "report_catalog_"
# Расширение файла отчёта.
REPORT_FILE_SUFFIX: Final[str] = ".xlsx"

# Статусы размещения, попадающие в отчёт.
REPORT_STATUSES: Final[tuple[str, ...]] = ("v", "o", "p")

# Подписи статусов размещения для колонки «статус размещения».
STATUS_LABELS: Final[dict[str, str]] = {
    "v": "Размещён",
    "o": "На модерации",
    "p": "В плане",
}

# Заголовки 19 колонок отчёта в заданном порядке.
REPORT_HEADERS: Final[list[str]] = [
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

# Колонка `id` (`product_id`), 1-based.
COL_PRODUCT_ID: Final[int] = 1
# Колонка `marketplace_id`, 1-based; скрыта в Excel.
COL_MARKETPLACE_ID: Final[int] = 2
# Колонка `kb` (`products.sku`), 1-based.
COL_KB: Final[int] = 3
# Колонка `Новая цена`, 1-based; Excel O.
COL_NEW_PRICE: Final[int] = 15
# Буква скрытого столбца `marketplace_id`.
MARKETPLACE_COLUMN_LETTER: Final[str] = "B"
# Буква столбца `Новая цена`.
NEW_PRICE_COLUMN_LETTER: Final[str] = "O"
# Буква входной цены G.
COST_PRICE_COLUMN_LETTER: Final[str] = "G"
# Буква цены продажи H.
SELLING_PRICE_COLUMN_LETTER: Final[str] = "H"
# Буква комиссии min I.
COMMISSION_MIN_COLUMN_LETTER: Final[str] = "I"
# Буква комиссии max J.
COMMISSION_MAX_COLUMN_LETTER: Final[str] = "J"

# Выравнивание по центру для ячеек начиная с 4-й колонки.
CENTER: Final[Alignment] = Alignment(horizontal="center")

# Недопустимые в имени листа Excel символы.
INVALID_SHEET_CHARS: Final[dict[int, int]] = str.maketrans(
    {char: ord(" ") for char in r"\/?*[]:"}
)

# Совместимость старых private-имён.
_COL_PRODUCT_ID: Final[int] = COL_PRODUCT_ID
_COL_MARKETPLACE_ID: Final[int] = COL_MARKETPLACE_ID
_COL_KB: Final[int] = COL_KB
_COL_NEW_PRICE: Final[int] = COL_NEW_PRICE
_INVALID_SHEET_CHARS: Final[dict[int, int]] = INVALID_SHEET_CHARS

__all__ = [name for name in globals() if name.isupper() and not name.startswith("_")]
