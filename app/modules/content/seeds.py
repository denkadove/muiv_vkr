"""Идемпотентные PostgreSQL inserts начального контента."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.modules.content.constants import (
    CONTENT_SEED_CATEGORIES,
    CONTENT_SEED_MATERIALS,
    INSERT_CATEGORY_SQL,
    INSERT_MATERIAL_SQL,
)


def content_seed_operations() -> list[tuple[str, dict[str, object]]]:
    """Возвращает SQL + params; аргументы нет; возвращает list; без изменений существующих строк."""
    operations: list[tuple[str, dict[str, object]]] = []
    current_time = datetime.now(timezone.utc).replace(tzinfo=None)

    for name in CONTENT_SEED_CATEGORIES:
        operations.append((INSERT_CATEGORY_SQL, {"name": name}))

    for slug, title, body, category, created_at, updated_at in CONTENT_SEED_MATERIALS:
        material_created_at = created_at or current_time
        material_updated_at = updated_at or material_created_at
        operations.append(
            (
                INSERT_MATERIAL_SQL,
                {
                    "title": title,
                    "slug": slug,
                    "body": body,
                    "category": category,
                    "created_at": material_created_at,
                    "updated_at": material_updated_at,
                },
            )
        )

    return operations


def seed_initial_content(session: Session) -> None:
    """Добавляет отсутствующие группы контента и материалы; session; None; без commit."""
    for sql, params in content_seed_operations():
        session.execute(text(sql), params)
