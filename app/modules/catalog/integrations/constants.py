"""Константы подмодуля `app.modules.catalog.integrations`."""

from typing import Final

from app.constants import OZON_MARKETPLACE_TYPE, WB_MARKETPLACE_TYPE, YANDEX_MARKETPLACE_TYPE

# Тип маркетплейса Ozon (реэкспорт).
# Тип маркетплейса Яндекс.Маркет (реэкспорт).
# Тип маркетплейса Wildberries (реэкспорт).

# Ozon Seller API `/v5/product/info/prices`.
OZON_PRICES_URL: Final[str] = "https://api-seller.ozon.ru/v5/product/info/prices"
# Ozon Seller API остатки FBS.
OZON_FBS_STOCKS_URL: Final[str] = "https://api-seller.ozon.ru/v2/product/info/stocks-by-warehouse/fbs"
# Размер страницы Ozon API.
OZON_PAGE_SIZE: Final[int] = 1000
# HTTP timeout запросов Ozon API, секунды.
OZON_REQUEST_TIMEOUT: Final[int] = 10
# Количество попыток Ozon API.
OZON_MAX_ATTEMPTS: Final[int] = 3

# WB Common API base URL.
WB_COMMON_API_BASE_URL: Final[str] = "https://common-api.wildberries.ru"
# WB Marketplace API base URL.
WB_MARKETPLACE_API_BASE_URL: Final[str] = "https://marketplace-api.wildberries.ru"
# WB API `/api/v1/tariffs/commission`.
WB_TARIFFS_COMMISSION_URL: Final[str] = f"{WB_COMMON_API_BASE_URL}/api/v1/tariffs/commission"
# Размер чанка `chrtIds` WB stocks.
WB_STOCKS_CHUNK_SIZE: Final[int] = 1000
# HTTP timeout запросов WB API, секунды.
WB_REQUEST_TIMEOUT: Final[int] = 10
# Количество попыток WB API.
WB_MAX_ATTEMPTS: Final[int] = 3

# Яндекс Маркет API base URL.
YANDEX_API_BASE_URL: Final[str] = "https://api.partner.market.yandex.ru"
# Яндекс Маркет API `/v2/tariffs/calculate`.
YANDEX_TARIFFS_URL: Final[str] = "https://api.partner.market.yandex.ru/v2/tariffs/calculate"
# Размер страницы Яндекс Маркет API.
YANDEX_PAGE_SIZE: Final[int] = 200
# Размер чанка категорий Яндекс Маркет API.
YANDEX_CATEGORY_CHUNK_SIZE: Final[int] = 100
# Размер чанка остатков Яндекс Маркет API.
YANDEX_STOCKS_CHUNK_SIZE: Final[int] = 500
# Статус доступности остатков Яндекс Маркет.
YANDEX_STOCK_AVAILABLE: Final[str] = "AVAILABLE"
# HTTP timeout запросов Яндекс Маркет API, секунды.
YANDEX_REQUEST_TIMEOUT: Final[int] = 10
# Количество попыток Яндекс Маркет API.
YANDEX_MAX_ATTEMPTS: Final[int] = 3

__all__ = [name for name in globals() if name.isupper() and not name.startswith("_")]
