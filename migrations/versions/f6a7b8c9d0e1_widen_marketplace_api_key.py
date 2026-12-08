"""Расширение поля marketplaces.api_key для WB-токенов.

Идентификатор ревизии: f6a7b8c9d0e1
Основана на ревизии: f5a6b7c8d9e0

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Идентификаторы ревизии Alembic.
revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, Sequence[str], None] = "f5a6b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Меняет `marketplaces.api_key` с `VARCHAR(255)` на `TEXT`.

    Особенности работы: SQLite-совместимый batch; nullable/unique сохраняются; данные не обрезаются; уже усечённые токены нужно ввести заново.

    Аргументы:
        нет.

    Возвращает:
        None: миграция выполнена.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.alter_column(
            "api_key",
            existing_type=sa.String(length=255),
            type_=sa.Text(),
            existing_nullable=True,
        )


def downgrade() -> None:
    """Возвращает `marketplaces.api_key` `TEXT` -> `VARCHAR(255)`.

    Особенности работы: SQLite-совместимый batch; длинные токены при откате могут обрезаться/не пройти проверку БД.

    Аргументы:
        нет.

    Возвращает:
        None: откат миграции выполнен.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое отката.
    """
    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.alter_column(
            "api_key",
            existing_type=sa.Text(),
            type_=sa.String(length=255),
            existing_nullable=True,
        )
