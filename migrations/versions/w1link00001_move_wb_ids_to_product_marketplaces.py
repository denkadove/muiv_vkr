"""move wb_subject_id, wb_parent_id, wb_chrt_id to product_marketplaces

Revision ID: w1link00001
Revises: m1price00004
Create Date: 2026-12-07

WB-поля становятся per-link:
- `product_marketplaces.wb_subject_id`
- `product_marketplaces.wb_parent_id`
- `product_marketplaces.wb_chrt_id`
копируются из `products` на каждую WB-связь (`marketplace_type='WB'`);
затем удаляются из `products`.
Текущий функционал сохраняется: `stock_*`,`price_*`,`primitive_*`,`price_types`,`product_marketplaces.wb_*`, Ozon/WB/Яндекс не меняются.
"""
import sqlalchemy as sa
from alembic import op

revision = "w1link00001"
down_revision = "m1price00004"
branch_labels = None
depends_on = None

WB_COLUMNS = ("wb_subject_id", "wb_parent_id", "wb_chrt_id")


def upgrade() -> None:
    """Добавляет WB-поля на `product_marketplaces`, копирует product-level -> WB-связи, удаляет из `products`."""
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        for name in WB_COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))

    op.execute(
        """
        UPDATE product_marketplaces
        SET wb_subject_id = (
                SELECT products.wb_subject_id FROM products WHERE products.id = product_marketplaces.product_id
            ),
            wb_parent_id = (
                SELECT products.wb_parent_id FROM products WHERE products.id = product_marketplaces.product_id
            ),
            wb_chrt_id = (
                SELECT products.wb_chrt_id FROM products WHERE products.id = product_marketplaces.product_id
            )
        WHERE marketplace_id IN (
            SELECT id FROM marketplaces WHERE marketplace_type = 'WB'
        )
        """
    )

    with op.batch_alter_table("products", schema=None) as batch_op:
        for name in WB_COLUMNS:
            batch_op.drop_column(name)


def downgrade() -> None:
    """Возвращает `products.wb_*`, восстанавливает из WB-связи, удаляет `product_marketplaces.wb_*`."""
    with op.batch_alter_table("products", schema=None) as batch_op:
        for name in WB_COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))

    for name in WB_COLUMNS:
        op.execute(
            f"""
            UPDATE products
            SET {name} = (
                SELECT pm.{name}
                FROM product_marketplaces pm
                JOIN marketplaces m ON m.id = pm.marketplace_id
                WHERE pm.product_id = products.id
                  AND m.marketplace_type = 'WB'
                  AND pm.{name} IS NOT NULL
                ORDER BY pm.marketplace_id
                LIMIT 1
            )
            """
        )

    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        for name in WB_COLUMNS:
            batch_op.drop_column(name)
