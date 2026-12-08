"""Создаёт начальные категории и материалы приложения.

Revision ID: appcontent001
Revises: extschemas001
Create Date: 2026-12-08
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

from app.modules.content.seeds import content_seed_operations


revision = "appcontent001"
down_revision = "extschemas001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Добавляет отсутствующий контент и группы пользователей; аргументы нет; возвращает None."""
    connection = op.get_bind()

    # Группы уже создаются extschemas001; повторная проверка не меняет существующие строки.
    connection.execute(
        text(
            "INSERT INTO public.user_groups (id, name, slug, active) VALUES "
            "(1, 'Администратор', 'admin', true), "
            "(2, 'Менеджер', 'manager', true), "
            "(3, 'Редактор', 'editor', true), "
            "(4, 'Пользователь', 'user', true) "
            "ON CONFLICT DO NOTHING"
        )
    )

    for sql, params in content_seed_operations():
        connection.execute(text(sql), params)


def downgrade() -> None:
    """Не удаляет пользовательский или начальный контент; аргументы нет; возвращает None."""
    # Безопасный пустой downgrade: нельзя удалять записи, которые могли существовать до migration.
    return None
