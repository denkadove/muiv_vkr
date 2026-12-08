"""Выбор PostgreSQL role и external schema по группе пользователя."""

import re

from app.constants import (
    DB_IDENTIFIER_PATTERN,
    GROUP_DB_ROLES,
    GROUP_EXTERNAL_SCHEMAS,
    PUBLIC_DB_ROLE,
    PUBLIC_EXTERNAL_SCHEMA,
)


def checked_db_identifier(value: str) -> str:
    """
    Проверяет безопасный SQL identifier.
    Аргументы: value - строка.
    Возвращает: str.
    Исключения: ValueError.
    """
    if re.fullmatch(DB_IDENTIFIER_PATTERN, value) is None:
        raise ValueError(f"Недопустимый SQL identifier: {value!r}")
    return value


def db_role_for_group(group_id: int | None) -> str:
    """
    Возвращает PostgreSQL role группы.
    Аргументы: group_id - id группы или None.
    Возвращает: str.
    Исключения: ValueError.
    """
    if group_id is None:
        return checked_db_identifier(PUBLIC_DB_ROLE)
    return checked_db_identifier(GROUP_DB_ROLES.get(group_id, PUBLIC_DB_ROLE))


def external_schema_for_group(group_id: int | None) -> str:
    """
    Возвращает external schema группы.
    Аргументы: group_id - id группы или None.
    Возвращает: str.
    Исключения: ValueError.
    """
    if group_id is None:
        return checked_db_identifier(PUBLIC_EXTERNAL_SCHEMA)
    return checked_db_identifier(GROUP_EXTERNAL_SCHEMAS.get(group_id, PUBLIC_EXTERNAL_SCHEMA))
