"""Добавление интеграции Wildberries.

Идентификатор ревизии: f5a6b7c8d9e0
Основана на ревизии: e4f5a6b7c8d9

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Идентификаторы ревизии Alembic.
revision: str = "f5a6b7c8d9e0"
down_revision: Union[str, Sequence[str], None] = "e4f5a6b7c8d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавляет WB-поля, nullable, без пересоздания таблиц.

    Особенности работы: SQLite-совместимый batch; API-ключ WB остаётся в `marketplaces.api_key`.

    Аргументы:
        нет.

    Возвращает:
        None: миграция выполнена.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.add_column(sa.Column("wb_warehouse_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("wb_selling_program", sa.String(length=20), nullable=False, server_default="FBS"))
        batch_op.add_column(sa.Column("wb_currency", sa.String(length=3), nullable=False, server_default="RUR"))
        batch_op.add_column(sa.Column("wb_locale", sa.String(length=5), nullable=False, server_default="ru"))

    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.add_column(sa.Column("wb_subject_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("wb_parent_id", sa.Integer(), nullable=True))

    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.add_column(sa.Column("wb_chrt_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("wb_stock", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("wb_data", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("wb_commission_percent", sa.Numeric(10, 4), nullable=True))
        batch_op.add_column(sa.Column("wb_updated_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("wb_error", sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Удаляет WB-поля.

    Особенности работы: SQLite-совместимый batch; удаляются только добавленные колонки.

    Аргументы:
        нет.

    Возвращает:
        None: откат миграции выполнен.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое отката.
    """
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.drop_column("wb_error")
        batch_op.drop_column("wb_updated_at")
        batch_op.drop_column("wb_commission_percent")
        batch_op.drop_column("wb_data")
        batch_op.drop_column("wb_stock")
        batch_op.drop_column("wb_chrt_id")

    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("wb_parent_id")
        batch_op.drop_column("wb_subject_id")

    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.drop_column("wb_locale")
        batch_op.drop_column("wb_currency")
        batch_op.drop_column("wb_selling_program")
        batch_op.drop_column("wb_warehouse_id")
