"""Сервисы настроек приложения; key-value `Setting`, типы поверх `value`."""

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from app.constants import (
    APP_NAME,
    CHANGELOG_CATEGORY,
    DEFAULT_CATEGORY_NAME,
    INFO_CATEGORY,
    SETTING_CHANGELOG_CATEGORY,
    SETTING_DEFAULT_CATEGORY_NAME,
    SETTING_INFO_CATEGORY,
)
from app.extensions import db
from app.modules.settings.models import Setting


def get_setting(key: str, default: str | None = None) -> str | None:
    """Читает настройку; `key`, `default`; `str | None`."""
    setting = db.session.get(Setting, key)
    return setting.value if setting else default


def set_setting(key: str, value: str | int | float | bool | None) -> None:
    """Сохраняет настройку; `key`, `value`; `None`; числа/bool -> строка."""
    stored = None if value is None else str(value)
    setting = db.session.get(Setting, key)
    if setting is None:
        db.session.add(Setting(key=key, value=stored))
    else:
        setting.value = stored
    db.session.commit()


def get_float_setting(key: str, default: float | None = None) -> float | None:
    """Читает `float`; `key`, `default`; `float | None`; пусто/бито -> `default`."""
    raw = get_setting(key)
    if raw is None or raw == "":
        return default
    try:
        return float(str(raw).replace(",", "."))
    except (TypeError, ValueError):
        return default


def get_int_setting(key: str, default: int | None = None) -> int | None:
    """Читает `int`; `key`, `default`; `int | None`; пусто/бито -> `default`."""
    raw = get_setting(key)
    if raw is None or raw == "":
        return default
    try:
        return int(Decimal(str(raw).replace(",", ".")))
    except (TypeError, ValueError, InvalidOperation):
        return default


def get_bool_setting(key: str, default: bool | None = None) -> bool | None:
    """Читает `bool`; `key`, `default`; `bool | None`; `1/true/yes/on` -> `True`, `0/false/no/off` -> `False`."""
    raw = get_setting(key)
    if raw is None or raw == "":
        return default
    value = str(raw).strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    return default


def get_decimal_setting(key: str, default: Decimal | None = None) -> Decimal | None:
    """Читает `Decimal`; `key`, `default`; `Decimal | None`; пусто/бито -> `default`."""
    raw = get_setting(key)
    if raw is None or raw == "":
        return default
    try:
        return Decimal(str(raw).replace(",", "."))
    except (InvalidOperation, TypeError, ValueError):
        return default


def get_json_setting(key: str, default: Any = None) -> Any:
    """Читает JSON; `key`, `default`; `Any`; пусто/бито -> `default`."""
    raw = get_setting(key)
    if raw is None or raw == "":
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def set_json_setting(key: str, value: Any) -> None:
    """Сохраняет JSON; `key`, `value`; `None`; `json.dumps`."""
    set_setting(key, json.dumps(value, ensure_ascii=False))


def get_info_category(default: str = INFO_CATEGORY) -> str:
    """Читает категорию информационных страниц; `default`; `str`."""
    return get_setting(SETTING_INFO_CATEGORY, default) or default


def get_changelog_category(default: str = CHANGELOG_CATEGORY) -> str:
    """Читает категорию истории изменений; `default`; `str`."""
    return get_setting(SETTING_CHANGELOG_CATEGORY, default) or default


def get_default_category_name(default: str = DEFAULT_CATEGORY_NAME) -> str:
    """Читает имя категории по умолчанию; `default`; `str`."""
    return get_setting(SETTING_DEFAULT_CATEGORY_NAME, default) or default


def seed_settings() -> None:
    """Создаёт отсутствующие `Setting` с дефолтами из `app.constants`; `None`; коммит."""
    defaults = {
        SETTING_INFO_CATEGORY: INFO_CATEGORY,
        SETTING_CHANGELOG_CATEGORY: CHANGELOG_CATEGORY,
        SETTING_DEFAULT_CATEGORY_NAME: DEFAULT_CATEGORY_NAME,
    }
    changed = False
    for key, value in defaults.items():
        if db.session.get(Setting, key) is None:
            db.session.add(Setting(key=key, value=value))
            changed = True
    if changed:
        db.session.commit()
