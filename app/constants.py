"""Общие константы приложения; `Setting` DB-настройки отдельно."""

from typing import Final

# Название приложения.
APP_NAME: Final[str] = "Консоль менеджера"

# База данных по умолчанию.
DEFAULT_DATABASE_URI: Final[str] = "postgresql+psycopg://muiv:muiv@localhost:5432/muiv"

# Группы пользователей.
ADMIN_GROUP_ID: Final[int] = 1
USER_GROUP_ID: Final[int] = 2
MANAGER_GROUP_ID: Final[int] = 3
GROUP_CHOICES: list[tuple[int, str]] = [
    (ADMIN_GROUP_ID, "Администратор"),
    (MANAGER_GROUP_ID, "Менеджер"),
    (USER_GROUP_ID, "Пользователь"),
]

# Категории по умолчанию.
DEFAULT_CATEGORY_NAME: Final[str] = "Без категории"
INFO_CATEGORY: Final[str] = "Информация"
CHANGELOG_CATEGORY: Final[str] = "Обновление функционала"

# Типы маркетплейсов; только эти три, `ВБ` нормализовано в `WB`.
OZON_MARKETPLACE_TYPE: Final[str] = "Озон"
YANDEX_MARKETPLACE_TYPE: Final[str] = "Яндекс"
WB_MARKETPLACE_TYPE: Final[str] = "WB"
ALLOWED_MARKETPLACE_TYPES: tuple[str, ...] = (
    OZON_MARKETPLACE_TYPE,
    YANDEX_MARKETPLACE_TYPE,
    WB_MARKETPLACE_TYPE,
)
MARKETPLACE_TYPE_CHOICES: list[tuple[str, str]] = [
    (YANDEX_MARKETPLACE_TYPE, YANDEX_MARKETPLACE_TYPE),
    (OZON_MARKETPLACE_TYPE, OZON_MARKETPLACE_TYPE),
    (WB_MARKETPLACE_TYPE, WB_MARKETPLACE_TYPE),
]
MARKETPLACE_TYPE_CHECK: Final[str] = (
    "marketplace_type IN ('Озон', 'Яндекс', 'WB')"
)


# Ключи `Setting` (DB key-value); значения по умолчанию выше.
SETTING_FEED_URL: Final[str] = "feed_url"
SETTING_DOLLAR_EXCHANGE_RATE: Final[str] = "dollar_exchange_rate"
SETTING_INFO_CATEGORY: Final[str] = "info_category"
SETTING_CHANGELOG_CATEGORY: Final[str] = "changelog_category"
SETTING_DEFAULT_CATEGORY_NAME: Final[str] = "default_category_name"
