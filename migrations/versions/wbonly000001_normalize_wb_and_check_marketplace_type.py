"""normalize WB marketplace type and check marketplace_type

Revision ID: wbonly000001
Revises: p1tinykey0001
Create Date: 2026-12-05

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "wbonly000001"
down_revision = "p1tinykey0001"
branch_labels = None
depends_on = None


def upgrade():
    """Нормализует `ВБ`->`WB`, добавляет CHECK только `Озон`/`Яндекс`/`WB`."""
    op.execute("UPDATE marketplaces SET marketplace_type = 'WB' WHERE marketplace_type = 'ВБ'")
    with op.batch_alter_table("marketplaces") as batch_op:
        batch_op.create_check_constraint(
            "ck_marketplaces_marketplace_type",
            "marketplace_type IN ('Озон', 'Яндекс', 'WB')",
        )


def downgrade():
    """Удаляет CHECK; `ВБ` не восстанавливает."""
    with op.batch_alter_table("marketplaces") as batch_op:
        batch_op.drop_constraint("ck_marketplaces_marketplace_type", type_="check")
