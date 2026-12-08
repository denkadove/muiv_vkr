"""Отдельные внешние схемы, роли и фиксированные права для каждой группы.

Revision ID: extschemas001
Revises: securekeys001
Create Date: 2026-12-08
"""

from __future__ import annotations

import re

from alembic import op
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.constants import (
    ADMIN_GROUP_ID,
    EDITOR_GROUP_ID,
    GROUP_DB_ROLES,
    GROUP_EXTERNAL_SCHEMAS,
    MANAGER_GROUP_ID,
    PUBLIC_DB_ROLE,
    PUBLIC_EXTERNAL_SCHEMA,
    USER_GROUP_ID,
)

revision = "extschemas001"
down_revision = "securekeys001"
branch_labels = None
depends_on = None


RESTRICTED_ROLES = [PUBLIC_DB_ROLE, *GROUP_DB_ROLES.values()]
IDENTIFIER_PATTERN = re.compile(r"[a-z][a-z0-9_]*")

PUBLIC_TABLES = [
    "alembic_version",
    "categories",
    "content_categories",
    "content_materials",
    "feedback",
    "marketplaces",
    "password_reset_tokens",
    "price_types",
    "primitive_prices",
    "primitive_stock",
    "primitives",
    "product_images",
    "product_marketplaces",
    "product_primitives",
    "products",
    "reports",
    "settings",
    "user",
    "user_groups",
    "warehouses",
]

MANAGER_TABLES = [
    "categories",
    "content_categories",
    "content_materials",
    "marketplaces",
    "primitive_prices",
    "primitive_stock",
    "primitives",
    "price_types",
    "product_images",
    "product_marketplaces",
    "product_primitives",
    "products",
    "reports",
    "settings",
    "user",
    "user_groups",
    "warehouses",
]

MANAGER_SIUD_TABLES = [
    "categories",
    "marketplaces",
    "primitives",
    "primitive_prices",
    "primitive_stock",
    "product_images",
    "product_marketplaces",
    "product_primitives",
    "products",
]

CONTENT_TABLES = ["content_categories", "content_materials"]
BASELINE_TABLES = ["settings", "user", "user_groups"]


def _safe_identifier(value: str) -> str:
    """Проверяет SQL identifier; value; возвращает str; исключение ValueError."""
    if IDENTIFIER_PATTERN.fullmatch(value) is None:
        raise ValueError(f"Недопустимый SQL identifier: {value!r}")
    return value


def _q(value: str) -> str:
    """Возвращает закавыченный identifier; value; возвращает str."""
    return '"' + _safe_identifier(value) + '"'


def _exec(sql: str) -> None:
    """Выполняет SQL; sql; возвращает None."""
    op.execute(sql)


def _create_role(role_name: str) -> None:
    """Создаёт NOLOGIN role, если её нет; role_name; возвращает None."""
    role_name = _safe_identifier(role_name)
    _exec(
        "DO $$ BEGIN "
        f"IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role_name}') THEN "
        f"CREATE ROLE {_q(role_name)} NOLOGIN; "
        "END IF; END $$;"
    )


def _create_view(schema_name: str, table_name: str) -> None:
    """Создаёт ORM-compatible view; schema_name,table_name; возвращает None."""
    schema_name = _safe_identifier(schema_name)
    table_name = _safe_identifier(table_name)
    _exec(
        f"CREATE OR REPLACE VIEW {_q(schema_name)}.{_q(table_name)} "
        f"AS SELECT * FROM public.{_q(table_name)}"
    )


def _grant(privileges: str, schema_name: str, table_name: str, role_name: str) -> None:
    """Выдаёт table privileges; privileges,schema_name,table_name,role_name; возвращает None."""
    schema_name = _safe_identifier(schema_name)
    table_name = _safe_identifier(table_name)
    role_name = _safe_identifier(role_name)
    _exec(
        f"GRANT {privileges} ON {_q(schema_name)}.{_q(table_name)} TO {_q(role_name)}"
    )


def _grant_schema(schema_name: str, role_name: str) -> None:
    """Выдаёт USAGE на schema; schema_name,role_name; возвращает None."""
    schema_name = _safe_identifier(schema_name)
    role_name = _safe_identifier(role_name)
    _exec(f"GRANT USAGE ON SCHEMA {_q(schema_name)} TO {_q(role_name)}")


def _row(conn: Connection, sql: str, params: dict[str, object]) -> dict | None:
    """Возвращает одну строку; conn,sql,params; возвращает dict | None."""
    result = conn.execute(text(sql), params).mappings().first()
    return dict(result) if result else None


def _owner_except(conn: Connection, column_name: str, value: str, group_id: int) -> int | None:
    """Находит владельца значения; conn,column_name,value,group_id; возвращает int | None."""
    column_name = _safe_identifier(column_name)
    row = conn.execute(
        text(
            f"SELECT id FROM user_groups WHERE {_q(column_name)} = :value "
            "AND id <> :group_id LIMIT 1"
        ),
        {"value": value, "group_id": group_id},
    ).first()
    return int(row[0]) if row else None


def _reset_user_groups_sequence(conn: Connection) -> None:
    """Синхронизирует sequence `user_groups_id_seq`; conn; возвращает None."""
    conn.execute(
        text(
            "SELECT setval(pg_get_serial_sequence('user_groups', 'id'), "
            "COALESCE((SELECT max(id) FROM user_groups), 1), true)"
        )
    )


def _migrate_user_groups() -> None:
    """Переносит `user id=2` + добавляет `manager`, `editor`, `user id=4`; возвращает None; исключение RuntimeError."""
    conn = op.get_bind()

    admin = _row(conn, "SELECT * FROM user_groups WHERE id = :id", {"id": ADMIN_GROUP_ID})
    id2 = _row(conn, "SELECT * FROM user_groups WHERE id = :id", {"id": MANAGER_GROUP_ID})
    id3 = _row(conn, "SELECT * FROM user_groups WHERE id = :id", {"id": EDITOR_GROUP_ID})
    id4 = _row(conn, "SELECT * FROM user_groups WHERE id = :id", {"id": USER_GROUP_ID})

    target_ready = (
        admin is not None
        and admin.get("slug") == "admin"
        and id2 is not None
        and id2.get("slug") == "manager"
        and id3 is not None
        and id3.get("slug") == "editor"
        and id4 is not None
        and id4.get("slug") == "user"
    )
    if target_ready:
        return

    if admin is None:
        if id2 is None and id3 is None and id4 is None:
            conn.execute(
                text(
                    "INSERT INTO user_groups (id, name, slug, active) VALUES "
                    "(:admin_id, 'Администратор', 'admin', true), "
                    "(:manager_id, 'Менеджер', 'manager', true), "
                    "(:editor_id, 'Редактор', 'editor', true), "
                    "(:user_id, 'Пользователь', 'user', true)"
                ),
                {
                    "admin_id": ADMIN_GROUP_ID,
                    "manager_id": MANAGER_GROUP_ID,
                    "editor_id": EDITOR_GROUP_ID,
                    "user_id": USER_GROUP_ID,
                },
            )
            _reset_user_groups_sequence(conn)
            return
        raise RuntimeError("user_groups admin отсутствует, но таблица не пуста; нужна ручная reconciliation.")

    if admin.get("slug") != "admin":
        raise RuntimeError("user_groups admin id не является slug=admin.")

    baseline_user = id2 is not None and id2.get("slug") == "user"
    if not baseline_user:
        raise RuntimeError("Ожидались actual baseline admin + user id=2 slug=user либо target id=1..4.")

    if id3 is not None:
        raise RuntimeError("user_groups editor id уже занят; нужна reconciliation.")
    if id4 is not None:
        raise RuntimeError("user_groups user id уже занят; нужна reconciliation.")

    old_user_active = bool(id2.get("active", True))
    conflicts = [
        ("slug", "manager", MANAGER_GROUP_ID),
        ("name", "Менеджер", MANAGER_GROUP_ID),
        ("slug", "editor", EDITOR_GROUP_ID),
        ("name", "Редактор", EDITOR_GROUP_ID),
        ("slug", "user", MANAGER_GROUP_ID),
        ("name", "Пользователь", MANAGER_GROUP_ID),
    ]
    for column_name, value, group_id in conflicts:
        owner = _owner_except(conn, column_name, value, group_id)
        if owner is not None:
            raise RuntimeError(f"Конфликт user_groups.{column_name}={value!r}; id={owner}.")

    conn.execute(
        text("UPDATE user_groups SET name = 'Менеджер', slug = 'manager' WHERE id = :id"),
        {"id": MANAGER_GROUP_ID},
    )
    conn.execute(
        text("INSERT INTO user_groups (id, name, slug, active) VALUES (:id, 'Редактор', 'editor', true)"),
        {"id": EDITOR_GROUP_ID},
    )
    conn.execute(
        text(
            "INSERT INTO user_groups (id, name, slug, active) "
            "VALUES (:id, 'Пользователь', 'user', :active)"
        ),
        {"id": USER_GROUP_ID, "active": old_user_active},
    )
    conn.execute(
        text("UPDATE \"user\" SET group_id = :user_id WHERE group_id = :manager_id"),
        {"user_id": USER_GROUP_ID, "manager_id": MANAGER_GROUP_ID},
    )
    _reset_user_groups_sequence(conn)


def _schema_role(schema_name: str) -> str:
    """Возвращает role для schema; schema_name; возвращает str; исключение ValueError."""
    if schema_name == PUBLIC_EXTERNAL_SCHEMA:
        return PUBLIC_DB_ROLE
    for group_id, schema in GROUP_EXTERNAL_SCHEMAS.items():
        if schema == schema_name:
            return GROUP_DB_ROLES[group_id]
    raise ValueError(f"Неизвестная schema: {schema_name!r}")


def upgrade() -> None:
    """Создаёт per-group schemas, views, roles, grants; migration `user_groups`; возвращает None."""
    _migrate_user_groups()

    admin_role = GROUP_DB_ROLES[ADMIN_GROUP_ID]
    manager_role = GROUP_DB_ROLES[MANAGER_GROUP_ID]
    editor_role = GROUP_DB_ROLES[EDITOR_GROUP_ID]
    user_role = GROUP_DB_ROLES[USER_GROUP_ID]
    public_role = PUBLIC_DB_ROLE

    admin_schema = GROUP_EXTERNAL_SCHEMAS[ADMIN_GROUP_ID]
    manager_schema = GROUP_EXTERNAL_SCHEMAS[MANAGER_GROUP_ID]
    editor_schema = GROUP_EXTERNAL_SCHEMAS[EDITOR_GROUP_ID]
    user_schema = GROUP_EXTERNAL_SCHEMAS[USER_GROUP_ID]
    public_schema = PUBLIC_EXTERNAL_SCHEMA

    schemas = [public_schema, *GROUP_EXTERNAL_SCHEMAS.values()]

    for role_name in RESTRICTED_ROLES:
        _create_role(role_name)

    for schema_name in schemas:
        _exec(f"CREATE SCHEMA IF NOT EXISTS {_q(schema_name)}")
        _grant_schema(schema_name, _schema_role(schema_name))

    # Администратор БД: полный ORM-compatible доступ + PostgreSQL full access.
    for table_name in PUBLIC_TABLES:
        _create_view(admin_schema, table_name)
    _grant_schema(admin_schema, admin_role)
    for table_name in PUBLIC_TABLES:
        _grant("SELECT, INSERT, UPDATE, DELETE", admin_schema, table_name, admin_role)
    _exec(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {_q(admin_role)} WITH GRANT OPTION")
    _exec(f"GRANT USAGE, CREATE ON SCHEMA public TO {_q(admin_role)}")
    _exec(f"GRANT REFERENCES, TRIGGER, TRUNCATE ON ALL TABLES IN SCHEMA public TO {_q(admin_role)}")
    _exec(f"GRANT CREATE ON SCHEMA {_q(admin_schema)} TO {_q(admin_role)}")
    _exec(
        "DO $$ BEGIN EXECUTE format('GRANT CREATE ON DATABASE %I TO %I', current_database(), "
        f"'{admin_role}'); END $$;"
    )
    for other_role in [manager_role, editor_role, user_role, public_role]:
        _exec(f"GRANT {_q(other_role)} TO {_q(admin_role)} WITH ADMIN OPTION")

    # Менеджер: магазины + товары + категории + примитивы + отчёты + зависимости текущего приложения.
    for table_name in MANAGER_TABLES:
        _create_view(manager_schema, table_name)
    for table_name in MANAGER_SIUD_TABLES:
        _grant("SELECT, INSERT, UPDATE, DELETE", manager_schema, table_name, manager_role)
    _grant("SELECT, INSERT, DELETE", manager_schema, "reports", manager_role)
    _grant("SELECT", manager_schema, "price_types", manager_role)
    _grant("SELECT", manager_schema, "warehouses", manager_role)
    _grant("SELECT", manager_schema, "settings", manager_role)
    _grant("SELECT", manager_schema, "user", manager_role)
    _grant("SELECT", manager_schema, "user_groups", manager_role)
    _grant("SELECT", manager_schema, "content_categories", manager_role)
    _grant("SELECT", manager_schema, "content_materials", manager_role)

    # Редактор: материалы + категории + базовые reads.
    for table_name in [*CONTENT_TABLES, *BASELINE_TABLES]:
        _create_view(editor_schema, table_name)
    _grant("SELECT, INSERT, UPDATE, DELETE", editor_schema, "content_categories", editor_role)
    _grant("SELECT, INSERT, UPDATE", editor_schema, "content_materials", editor_role)
    for table_name in BASELINE_TABLES:
        _grant("SELECT", editor_schema, table_name, editor_role)

    # Пользователь: материалы + свой профиль + базовые reads.
    for table_name in [*CONTENT_TABLES, *BASELINE_TABLES]:
        _create_view(user_schema, table_name)
    _grant("SELECT", user_schema, "content_categories", user_role)
    _grant("SELECT", user_schema, "content_materials", user_role)
    for table_name in BASELINE_TABLES:
        _grant("SELECT", user_schema, table_name, user_role)
    _exec(
        f"GRANT UPDATE (name, phone, position, department, avatar, password) "
        f"ON {_q(user_schema)}.\"user\" TO {_q(user_role)}"
    )

    # Анонимный доступ + login + registration + password reset + публичный контент.
    for table_name in [*CONTENT_TABLES, "password_reset_tokens", *BASELINE_TABLES]:
        _create_view(public_schema, table_name)
    _grant("SELECT", public_schema, "content_categories", public_role)
    _grant("SELECT", public_schema, "content_materials", public_role)
    _grant("SELECT", public_schema, "settings", public_role)
    _grant("SELECT", public_schema, "user", public_role)
    _grant("SELECT", public_schema, "user_groups", public_role)
    _grant("INSERT", public_schema, "user", public_role)
    _exec(
        f"GRANT UPDATE (last_visit, password) ON {_q(public_schema)}.\"user\" TO {_q(public_role)}"
    )
    _grant("SELECT, INSERT, UPDATE, DELETE", public_schema, "password_reset_tokens", public_role)

    # Flask session user должен уметь SET SESSION ROLE app_*; отдельный app_auth не добавляется.
    for role_name in RESTRICTED_ROLES:
        _exec(f"GRANT {_q(role_name)} TO CURRENT_USER")

    restricted_role_list = ", ".join(_q(role_name) for role_name in RESTRICTED_ROLES)
    _exec(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, {restricted_role_list}")
    _exec(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC, {restricted_role_list}")
    _exec(f"REVOKE ALL ON SCHEMA public FROM PUBLIC, {restricted_role_list}")

    _exec(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {_q(admin_role)}")
    _exec(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {_q(manager_role)}")
    _exec(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {_q(editor_role)}")
    _exec(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {_q(public_role)}")

    _exec(f"GRANT USAGE ON SCHEMA public TO {_q(admin_role)}")
    _exec(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {_q(admin_role)}")


def downgrade() -> None:
    """Блокирует destructive downgrade; restoration `public` grants / `user_groups` / schemas требует backup; возвращает None; исключение RuntimeError."""
    raise RuntimeError(
        "Downgrade extschemas001 заблокирован: сначала backup; restore `public` grants, "
        "`user_groups`, `user.group_id`, external schemas/roles; no automatic destructive rollback."
    )
