"""remove unused settings.dollar_exchange_rate column

Revision ID: dropsettingdlr001
Revises: wbonly000001
Create Date: 2026-12-06

"""
import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = "dropsettingdlr001"
down_revision = "wbonly000001"
branch_labels = None
depends_on = None


def upgrade():
    """Удаляет неиспользуемую колонку `settings.dollar_exchange_rate`."""
    with op.batch_alter_table("settings") as batch_op:
        batch_op.drop_column("dollar_exchange_rate")


def downgrade():
    """Возвращает пустую колонку `settings.dollar_exchange_rate`."""
    with op.batch_alter_table("settings") as batch_op:
        batch_op.add_column(sa.Column("dollar_exchange_rate", sa.Float(), nullable=True))
