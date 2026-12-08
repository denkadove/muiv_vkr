"""Добавление цен по маркетплейсам: price_ozon, price_yandex, price_wb.

Revision ID: c1d4f8a9b2e3
Revises: f0a030647f26

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Идентификаторы ревизии Alembic.
revision: str = "c1d4f8a9b2e3"
down_revision: Union[str, Sequence[str], None] = "f0a030647f26"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Переименовывает selling_price в price_ozon и добавляет цены Яндекса/ВБ.

    Особенности работы:
        - сначала NULL в selling_price заменяются на 0;
        - batch_alter_table совместим с SQLite;
        - существующие товары получают price_yandex = price_ozon, price_wb = price_ozon;
        - price_ozon NOT NULL DEFAULT 0; новые цены NOT NULL DEFAULT 0.
    Аргументы: нет.
    Возвращает: None.
    Исключения: ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    op.execute("UPDATE products SET selling_price = 0 WHERE selling_price IS NULL")

    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.alter_column(
            "selling_price",
            new_column_name="price_ozon",
            existing_type=sa.Numeric(10, 2),
            existing_nullable=True,
            nullable=False,
            server_default=sa.text("0"),
        )
        batch_op.add_column(
            sa.Column("price_yandex", sa.Numeric(10, 2), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("price_wb", sa.Numeric(10, 2), nullable=False, server_default="0")
        )

    # Текущая цена Озона копируется в остальные цены для существующих товаров.
    op.execute("UPDATE products SET price_yandex = price_ozon")
    op.execute("UPDATE products SET price_wb = price_ozon")


def downgrade() -> None:
    """Убирает price_yandex/price_wb и возвращает selling_price.

    Особенности работы: batch_alter_table совместим с SQLite;
    selling_price снова nullable без server_default.
    Аргументы: нет.
    Возвращает: None.
    Исключения: ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    # TODO: downgrade с минимальной потерей данных — цены Яндекса и ВБ (price_yandex, price_wb) удаляются безвозвратно; price_ozon сохраняется в selling_price.
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("price_yandex")
        batch_op.drop_column("price_wb")
        batch_op.alter_column(
            "price_ozon",
            new_column_name="selling_price",
            existing_type=sa.Numeric(10, 2),
            existing_nullable=False,
            nullable=True,
            server_default=None,
        )
