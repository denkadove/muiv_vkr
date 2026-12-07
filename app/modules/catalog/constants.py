"""Константы модуля каталога."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Final

from app.constants import (
    ALLOWED_MARKETPLACE_TYPES,
    MARKETPLACE_TYPE_CHECK,
    MARKETPLACE_TYPE_CHOICES,
    OZON_MARKETPLACE_TYPE,
    SETTING_DOLLAR_EXCHANGE_RATE,
    WB_MARKETPLACE_TYPE,
    YANDEX_MARKETPLACE_TYPE,
)
from app.modules.catalog.values import to_float

# Максимальное число фото товара.
MAX_PRODUCT_IMAGES: Final[int] = 10
# Максимальный размер XML-фида для импорта примитивов.
MAX_FEED_SIZE: Final[int] = 50 * 1024 * 1024
# Разрешённые расширения фото товара.
ALLOWED_IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset({"png", "jpg", "jpeg", "gif", "webp"})
# Разрешённые расширения сертификата соответствия.
ALLOWED_CERT_EXTENSIONS: Final[frozenset[str]] = frozenset({"pdf", "png", "jpg", "jpeg"})

# Поля товара для проверки отсутствия остатков.
NO_STOCK_FIELDS: Final[tuple[str, ...]] = (
    "stock_spb_tp", "stock_msk", "stock_spb_osh", "stock_spb_svh", "stock_spb_bsho",
)

# Копируемые при редактировании поля Яндекс-связи.
YANDEX_LINK_FIELDS: Final[tuple[str, ...]] = (
    "yandex_stock",
    "yandex_data",
    "yandex_agency_commission",
    "yandex_total_tariffs",
    "yandex_updated_at",
    "yandex_error",
)

# Копируемые при редактировании поля WB-связи, включая per-link WB-идентификаторы.
WB_LINK_FIELDS: Final[tuple[str, ...]] = (
    "wb_stock",
    "wb_data",
    "wb_commission_percent",
    "wb_updated_at",
    "wb_error",
    "wb_subject_id",
    "wb_parent_id",
    "wb_chrt_id",
)

# Все поля связи, сохраняемые при пересоздании `product_marketplaces`.
IMPORT_LINK_FIELDS: Final[tuple[str, ...]] = (
    "external_offer_id",
    "ozon_product_id",
    "ozon_data",
    "commission_fbo",
    "commission_fbs",
    "commission_fbp",
    "commission_rfbs",
    "ozon_price",
    "ozon_updated_at",
    "ozon_error",
    "ozon_fbs_stock",
) + YANDEX_LINK_FIELDS + WB_LINK_FIELDS

# Код склада остатков SPB TP.
WAREHOUSE_SPB_TP: Final[str] = "ism_spb_tp_73"
# Код склада остатков MSK.
WAREHOUSE_MSK: Final[str] = "msk_salarevo_278"
# Код склада остатков SPB OSH.
WAREHOUSE_SPB_OSH: Final[str] = "osha_spb_tp_305"
# Код склада остатков SPB SVH.
WAREHOUSE_SPB_SVH: Final[str] = "svh_179"
# Код склада остатков SPB BSHO.
WAREHOUSE_SPB_BSHO: Final[str] = "bsho_spb_tp_2"

# Список складов остатков для сидинга `warehouses`.
WAREHOUSES: Final[tuple[tuple[str, str], ...]] = (
    (WAREHOUSE_SPB_TP, "SPB TP"),
    (WAREHOUSE_MSK, "MSK"),
    (WAREHOUSE_SPB_OSH, "SPB OSH"),
    (WAREHOUSE_SPB_SVH, "SPB SVH"),
    (WAREHOUSE_SPB_BSHO, "SPB BSHO"),
)

# XML-теги `remainder_*` фида -> склад + поля `primitive_stock`.
STOCK_FEED_MAPPING: Final[tuple[tuple[str, str, str], ...]] = (
    (WAREHOUSE_SPB_TP, "remainder_ism_spb_tp_73", "remainder_ism_spb_tp_reserve_73"),
    (WAREHOUSE_MSK, "remainder_msk_salarevo_278", "remainder_msk_salarevo_reserve_278"),
    (WAREHOUSE_SPB_OSH, "remainder_osha_spb_tp_305", "remainder_osha_spb_tp_reserve_305"),
    (WAREHOUSE_SPB_SVH, "remainder_svh_179", "remainder_svh_reserve_179"),
    (WAREHOUSE_SPB_BSHO, "remainder_bsho_spb_tp_2", "remainder_bsho_spb_tp_reserve_2"),
)

# Тип цены примитива `price_208` (розничная).
PRICE_TYPE_208: Final[str] = "price_208"
# Тип цены примитива `price_213` (скидочная).
PRICE_TYPE_213: Final[str] = "price_213"
# Тип цены примитива `price_004` (входная).
PRICE_TYPE_004: Final[str] = "price_004"
# Валюта рублей.
CURRENCY_RUB: Final[str] = "RUB"
# Валюта долларов США.
CURRENCY_USD: Final[str] = "USD"

# Типы цены примитива для сидинга `price_types`.
PRICE_TYPES: Final[tuple[tuple[str, str], ...]] = (
    (PRICE_TYPE_208, "Розничная цена"),
    (PRICE_TYPE_213, "Скидочная цена"),
    (PRICE_TYPE_004, "Входная цена"),
)

# XML-теги `price_*` фида -> конвертер + тип цены + валюта.
PRICE_FEED_MAPPING: Final[tuple[tuple[str, Callable[[object], float], str, str], ...]] = (
    ("price_208_rub", to_float, PRICE_TYPE_208, CURRENCY_RUB),
    ("price_208_usd", to_float, PRICE_TYPE_208, CURRENCY_USD),
    ("price_213_rub", to_float, PRICE_TYPE_213, CURRENCY_RUB),
    ("price_213_usd", to_float, PRICE_TYPE_213, CURRENCY_USD),
    ("price_004_rub", to_float, PRICE_TYPE_004, CURRENCY_RUB),
    ("price_004_usd", to_float, PRICE_TYPE_004, CURRENCY_USD),
)

# Поле цены товара на Ozon.
PRICE_FIELD_OZON: Final[str] = "price_ozon"
# Поле цены товара на Яндекс.Маркете.
PRICE_FIELD_YANDEX: Final[str] = "price_yandex"
# Поле цены товара на Wildberries.
PRICE_FIELD_WB: Final[str] = "price_wb"

# Цент (копейки/доллары) для округления `Decimal`.
CENT: Final[Decimal] = Decimal("0.01")
# Ключ `settings` с курсом доллара.
EXCHANGE_RATE_SETTING: Final[str] = SETTING_DOLLAR_EXCHANGE_RATE

# Статус размещения: размещён.
PRODUCT_MARKETPLACE_STATUS_PLACED: Final[str] = "v"
# Статус размещения: на модерации.
PRODUCT_MARKETPLACE_STATUS_MODERATION: Final[str] = "o"
# Статус размещения: не размещён.
PRODUCT_MARKETPLACE_STATUS_NOT_PLACED: Final[str] = "x"
# Статус размещения: снят.
PRODUCT_MARKETPLACE_STATUS_REMOVED: Final[str] = "N"
# Статус размещения: в плане.
PRODUCT_MARKETPLACE_STATUS_PLANNED: Final[str] = "p"
# Статус по умолчанию для `product_marketplaces.status`.
DEFAULT_PRODUCT_MARKETPLACE_STATUS: Final[str] = PRODUCT_MARKETPLACE_STATUS_NOT_PLACED
# Все допустимые статусы размещения.
PRODUCT_MARKETPLACE_STATUS_CODES: Final[tuple[str, ...]] = (
    PRODUCT_MARKETPLACE_STATUS_PLACED,
    PRODUCT_MARKETPLACE_STATUS_MODERATION,
    PRODUCT_MARKETPLACE_STATUS_NOT_PLACED,
    PRODUCT_MARKETPLACE_STATUS_REMOVED,
    PRODUCT_MARKETPLACE_STATUS_PLANNED,
)
# Выбор статусов для формы.
PRODUCT_MARKETPLACE_STATUS_CHOICES: Final[list[tuple[str, str]]] = [
    (PRODUCT_MARKETPLACE_STATUS_PLACED, "Размещён"),
    (PRODUCT_MARKETPLACE_STATUS_MODERATION, "На модерации"),
    (PRODUCT_MARKETPLACE_STATUS_NOT_PLACED, "Не размещён"),
    (PRODUCT_MARKETPLACE_STATUS_REMOVED, "Снят"),
    (PRODUCT_MARKETPLACE_STATUS_PLANNED, "В плане"),
]

# Ozon sales percent API key -> commission column.
PERCENT_FIELDS: Final[dict[str, str]] = {
    "sales_percent_fbo": "commission_fbo",
    "sales_percent_fbs": "commission_fbs",
    "sales_percent_fbp": "commission_fbp",
    "sales_percent_rfbs": "commission_rfbs",
}
# Размер чанка `offer_id` Ozon API.
OFFER_CHUNK_SIZE: Final[int] = 1000
# Ozon: неполные данные/ошибка.
OZON_INCOMPLETE_MESSAGE: Final[str] = "Ошибка."
# Ozon: товар не найден.
OZON_NOT_FOUND_MESSAGE: Final[str] = "Не найдено в Ozon"

# WB: тип ошибки WB API.
WB_NOT_FOUND: Final[str] = "WB_NOT_FOUND"
# WB: неполные данные/ошибка.
WB_INCOMPLETE_MESSAGE: Final[str] = "Ошибка."
# WB: товар/категория не найдены.
WB_NOT_FOUND_MESSAGE: Final[str] = "Не найдено в WB"
# WB selling program FBS.
WB_SELLING_PROGRAM_FBS: Final[str] = "FBS"
# WB selling program FBW.
WB_SELLING_PROGRAM_FBW: Final[str] = "FBW"
# WB commission key FBS.
WB_COMMISSION_FBS_KEY: Final[str] = "kgvpMarketplace"
# WB commission key FBW.
WB_COMMISSION_FBW_KEY: Final[str] = "paidStorageKgvp"
# WB default `wb_selling_program`.
WB_DEFAULT_SELLING_PROGRAM: Final[str] = WB_SELLING_PROGRAM_FBS
# WB default `wb_currency`.
WB_DEFAULT_CURRENCY: Final[str] = "RUR"
# WB default `wb_locale`.
WB_DEFAULT_LOCALE: Final[str] = "ru"

# Яндекс: тип ошибки.
YANDEX_NOT_FOUND: Final[str] = "YANDEX_NOT_FOUND"
# Яндекс: неполные данные/ошибка.
YANDEX_INCOMPLETE_MESSAGE: Final[str] = "Ошибка."
# Яндекс: товар/категория не найдены.
YANDEX_NOT_FOUND_MESSAGE: Final[str] = "Не найдено в Яндекс Маркете"
# Тип тарифа агентской комиссии Яндекс.
AGENCY_COMMISSION_TYPE: Final[str] = "AGENCY_COMMISSION"
# Яндекс `frequency`.
DEFAULT_FREQUENCY: Final[str] = "DAILY"
# Яндекс `paymentDelayWeeks`.
DEFAULT_PAYMENT_DELAY_WEEKS: Final[int] = 0
# Яндекс `currency`.
DEFAULT_CURRENCY: Final[str] = "RUR"
# Яндекс selling program FBS.
YANDEX_SELLING_PROGRAM_FBS: Final[str] = "FBS"

# Логистические поля Ozon FBS min.
FBS_MIN_FIELDS: Final[tuple[str, ...]] = (
    "fbs_first_mile_min_amount",
    "fbs_direct_flow_trans_min_amount",
    "fbs_deliv_to_customer_amount",
)
# Логистические поля Ozon FBS max.
FBS_MAX_FIELDS: Final[tuple[str, ...]] = (
    "fbs_first_mile_max_amount",
    "fbs_direct_flow_trans_max_amount",
    "fbs_deliv_to_customer_amount",
)

__all__ = [
    name
    for name in globals()
    if name.isupper() and not name.startswith("_")
]
