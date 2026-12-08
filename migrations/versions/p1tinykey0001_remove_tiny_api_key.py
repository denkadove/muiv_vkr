"""remove tiny api key setting

Revision ID: p1tinykey0001
Revises: p1wbchrt0001
Create Date: 2026-12-05

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "p1tinykey0001"
down_revision = "p1wbchrt0001"
branch_labels = None
depends_on = None


def upgrade():
    """Удаляет `tiny_api_key` из `settings`, schema не меняется."""
    op.execute("DELETE FROM settings WHERE key = 'tiny_api_key'")


def downgrade():
    """Не восстанавливает секрет `tiny_api_key`."""
    pass
