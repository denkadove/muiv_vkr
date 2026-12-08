"""Добавление полей интеграции с Яндекс.Маркетом.

Идентификатор ревизии: d2e5a6f7b8c9
Основана на ревизии: c1d4f8a9b2e3

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Идентификаторы ревизии Alembic.
revision: str = "d2e5a6f7b8c9"
down_revision: Union[str, Sequence[str], None] = "c1d4f8a9b2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавляет поля интеграции с Яндекс.Маркетом.

    Особенности работы:
        - `op.batch_alter_table(..., schema=None)` совместимо с SQLite;
        - новые NOT NULL-поля имеют `server_default`, существующие строки заполняются безопасно;
        - nullable-поля добавляются без значения.

    Аргументы:
        нет.

    Возвращает:
        None: миграция выполнена.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое миграции.
    """
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("yandex_category_id", sa.Integer(), nullable=True)
        )

    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("yandex_campaign_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("yandex_business_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "yandex_selling_program",
                sa.String(length=20),
                nullable=False,
                server_default="FBS",
            )
        )
        batch_op.add_column(
            sa.Column(
                "yandex_frequency",
                sa.String(length=20),
                nullable=False,
                server_default="DAILY",
            )
        )
        batch_op.add_column(
            sa.Column(
                "yandex_payment_delay_weeks",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "yandex_currency",
                sa.String(length=3),
                nullable=False,
                server_default="RUR",
            )
        )

    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.add_column(sa.Column("yandex_data", sa.JSON(), nullable=True))
        batch_op.add_column(
            sa.Column("yandex_agency_commission", sa.Numeric(10, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("yandex_total_tariffs", sa.Numeric(10, 2), nullable=True)
        )
        batch_op.add_column(
            sa.Column("yandex_updated_at", sa.DateTime(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("yandex_error", sa.String(length=255), nullable=True)
        )


def downgrade() -> None:
    """Удаляет поля интеграции с Яндекс.Маркетом.

    Особенности работы:
        - `op.batch_alter_table(..., schema=None)` совместимо с SQLite;
        - удаляются ровно колонки, добавленные в `upgrade()`;
        - порядок обратный порядку добавления.

    Аргументы:
        нет.

    Возвращает:
        None: откат миграции выполнен.

    Исключения:
        Ошибки Alembic/SQLAlchemy при сбое отката.
    """
    with op.batch_alter_table("product_marketplaces", schema=None) as batch_op:
        batch_op.drop_column("yandex_error")
        batch_op.drop_column("yandex_updated_at")
        batch_op.drop_column("yandex_total_tariffs")
        batch_op.drop_column("yandex_agency_commission")
        batch_op.drop_column("yandex_data")

    with op.batch_alter_table("marketplaces", schema=None) as batch_op:
        batch_op.drop_column("yandex_currency")
        batch_op.drop_column("yandex_payment_delay_weeks")
        batch_op.drop_column("yandex_frequency")
        batch_op.drop_column("yandex_selling_program")
        batch_op.drop_column("yandex_business_id")
        batch_op.drop_column("yandex_campaign_id")

    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("yandex_category_id")
