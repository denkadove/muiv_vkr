"""add content_category parent_id

Revision ID: c0nt3nt00002
Revises: c0nt3nt00001
Create Date: 2026-12-05

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c0nt3nt00002"
down_revision = "c0nt3nt00001"
branch_labels = None
depends_on = None

FK_NAME = "fk_content_categories_parent_id"


def upgrade():
    """Добавляет parent_id в content_categories (self-FK, ON DELETE SET NULL); SQLite — через batch."""
    with op.batch_alter_table("content_categories") as batch_op:
        batch_op.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(FK_NAME, "content_categories", ["parent_id"], ["id"], ondelete="SET NULL")


def downgrade():
    """Удаляет parent_id из content_categories; SQLite — через batch."""
    with op.batch_alter_table("content_categories") as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_column("parent_id")
