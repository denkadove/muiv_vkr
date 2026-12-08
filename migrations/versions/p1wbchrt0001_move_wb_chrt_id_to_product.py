"""move wb_chrt_id to products

Revision ID: p1wbchrt0001
Revises: c0nt3nt00002
Create Date: 2026-12-05

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "p1wbchrt0001"
down_revision = "c0nt3nt00002"
branch_labels = None
depends_on = None


def upgrade():
    """Переносит `wb_chrt_id` из `product_marketplaces` в `products`, одно значение на товар."""
    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("wb_chrt_id", sa.Integer(), nullable=True))

    # заполняем `wb_chrt_id`; для конфликтного товара 1034 оставляем 804311099
    op.execute("""
        UPDATE products
        SET wb_chrt_id = (
            SELECT product_marketplaces.wb_chrt_id
            FROM product_marketplaces
            WHERE product_marketplaces.product_id = products.id
              AND product_marketplaces.wb_chrt_id IS NOT NULL
              AND product_marketplaces.wb_chrt_id >= 1
            ORDER BY product_marketplaces.marketplace_id
            LIMIT 1
        )
    """)
    op.execute("UPDATE products SET wb_chrt_id = 804311099 WHERE id = 1034")

    with op.batch_alter_table("product_marketplaces") as batch_op:
        batch_op.drop_column("wb_chrt_id")


def downgrade():
    """Возвращает `wb_chrt_id` в `product_marketplaces`, копируя значение товара на WB-связи."""
    with op.batch_alter_table("product_marketplaces") as batch_op:
        batch_op.add_column(sa.Column("wb_chrt_id", sa.Integer(), nullable=True))

    op.execute("""
        UPDATE product_marketplaces
        SET wb_chrt_id = (
            SELECT products.wb_chrt_id
            FROM products
            WHERE products.id = product_marketplaces.product_id
        )
        WHERE marketplace_id IN (
            SELECT id FROM marketplaces WHERE marketplace_type IN ('WB', 'ВБ')
        )
    """)

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_column("wb_chrt_id")
