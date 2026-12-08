"""wb_chrt_id -> BigInteger

Revision ID: w1link00002
Revises: w1link00001
Create Date: 2026-12-07

"""
from alembic import op
import sqlalchemy as sa


# Идентификаторы ревизии Alembic.
revision = "w1link00002"
down_revision = "w1link00001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Расширяет `product_marketplaces.wb_chrt_id` до BIGINT; аргументы нет; возвращает `None`."""
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.alter_column(
            "wb_chrt_id",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=True,
        )


def downgrade() -> None:
    """Возвращает `wb_chrt_id` к INTEGER; большие значения мешают откату; аргументы нет; возвращает `None`."""
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.alter_column(
            "wb_chrt_id",
            existing_type=sa.BigInteger(),
            type_=sa.Integer(),
            existing_nullable=True,
        )
