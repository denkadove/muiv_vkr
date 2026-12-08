"""Добавление остатков Яндекс Маркета для связи товара и магазина.

Идентификатор ревизии: e4f5a6b7c8d9
Основана на ревизии: d2e5a6f7b8c9

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Идентификаторы ревизии Alembic.
revision: str = "e4f5a6b7c8d9"
down_revision: Union[str, Sequence[str], None] = "d2e5a6f7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавляет `product_marketplaces.yandex_stock`.

    Особенности работы: SQLite-совместимый batch; поле nullable, пустые данные не заполняются нулями.

    Аргументы:
        нет.

    Возвращает:
        None: миграция выполнена.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.add_column(sa.Column("yandex_stock", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Удаляет `product_marketplaces.yandex_stock`.

    Особенности работы: SQLite-совместимый batch; удаляется только добавленная колонка.

    Аргументы:
        нет.

    Возвращает:
        None: откат миграции выполнен.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое отката.
    """
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.drop_column("yandex_stock")
