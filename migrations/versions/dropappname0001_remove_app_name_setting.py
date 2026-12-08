"""remove app_name setting

Revision ID: dropappname0001
Revises: dropsettingdlr001
Create Date: 2026-12-06

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = "dropappname0001"
down_revision = "dropsettingdlr001"
branch_labels = None
depends_on = None


def upgrade():
    """Удаляет `app_name` из `Setting`; приложение использует `app.constants.APP_NAME`."""
    op.execute("DELETE FROM settings WHERE key = 'app_name'")


def downgrade():
    """`app_name` не восстанавливает; настройка больше не используется."""
    pass
