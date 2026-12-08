"""Константы настроек; общие константы реэкспортируются из `app.constants`."""

from app.constants import (
    ADMIN_GROUP_ID,
    DEFAULT_CATEGORY_NAME,
    EDITOR_GROUP_ID,
    GROUP_CHOICES,
    MANAGER_GROUP_ID,
    USER_GROUP_ID,
)

__all__ = [
    "ADMIN_GROUP_ID",
    "EDITOR_GROUP_ID",
    "USER_GROUP_ID",
    "MANAGER_GROUP_ID",
    "DEFAULT_CATEGORY_NAME",
    "GROUP_CHOICES",
]
