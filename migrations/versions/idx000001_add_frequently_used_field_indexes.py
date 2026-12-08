"""Добавляет индексы для часто используемых полей.

Revision ID: idx000001
Revises: appcontent001
Create Date: 2026-12-08
"""

from __future__ import annotations

from alembic import op


revision = "idx000001"
down_revision = "appcontent001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Создаёт недостающие B-tree-индексы; аргументы нет; возвращает None."""
    op.execute("RESET ROLE")
    op.create_index("ix_products_category_id", "products", ["category_id"], unique=False, schema="public")
    op.create_index(
        "ix_product_marketplaces_marketplace_id_status",
        "product_marketplaces",
        ["marketplace_id", "status"],
        unique=False,
        schema="public",
    )
    op.create_index(
        "ix_product_primitives_primitive_id_product_id",
        "product_primitives",
        ["primitive_id", "product_id"],
        unique=False,
        schema="public",
    )
    op.create_index("ix_product_images_product_id", "product_images", ["product_id"], unique=False, schema="public")
    op.create_index("ix_user_group_id_active", "user", ["group_id", "active"], unique=False, schema="public")
    op.create_index("ix_feedback_active_created_at", "feedback", ["active", "created_at"], unique=False, schema="public")
    op.create_index("ix_reports_active_created_at", "reports", ["active", "created_at"], unique=False, schema="public")
    op.create_index(
        "ix_content_materials_active_created_at",
        "content_materials",
        ["active", "created_at"],
        unique=False,
        schema="public",
    )


def downgrade() -> None:
    """Удаляет индексы этой migration; аргументы нет; возвращает None."""
    op.execute("RESET ROLE")
    op.drop_index("ix_content_materials_active_created_at", table_name="content_materials", schema="public")
    op.drop_index("ix_reports_active_created_at", table_name="reports", schema="public")
    op.drop_index("ix_feedback_active_created_at", table_name="feedback", schema="public")
    op.drop_index("ix_user_group_id_active", table_name="user", schema="public")
    op.drop_index("ix_product_images_product_id", table_name="product_images", schema="public")
    op.drop_index("ix_product_primitives_primitive_id_product_id", table_name="product_primitives", schema="public")
    op.drop_index("ix_product_marketplaces_marketplace_id_status", table_name="product_marketplaces", schema="public")
    op.drop_index("ix_products_category_id", table_name="products", schema="public")
