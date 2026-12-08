"""extract primitive_warehouse_prices

Revision ID: m1price00003
Revises: m1stock00002
Create Date: 2026-12-07

Вариант нормализации складских цен примитивов:
- `primitive_warehouse_prices(primitive_id, warehouse_id, currency, price)`;
- 1 строка = примитив × склад × валюта;
- `currency IN ('RUB','USD')`;
- склады цен `price_208`, `price_213`, `price_004` отдельны от складов остатков `primitive_stock`;
- XML-теги `price_208_rub`, `price_208_usd`, `price_213_rub`, `price_213_usd`, `price_004_rub`, `price_004_usd` сохраняются;
- `primitive.price_*` сохраняются как read-only ORM-свойства.
"""
import sqlalchemy as sa
from alembic import op

revision = "m1price00003"
down_revision = "m1stock00002"
branch_labels = None
depends_on = None

OLD_PRICE_COLUMNS = (
    "price_208_rub",
    "price_208_usd",
    "price_213_rub",
    "price_213_usd",
    "price_004_rub",
    "price_004_usd",
)

# warehouse_code, name, old_column, currency
PRICE_WAREHOUSES = (
    ("price_208", "Склад 208 (цены)", "price_208_rub", "RUB"),
    ("price_208", "Склад 208 (цены)", "price_208_usd", "USD"),
    ("price_213", "Склад 213 (цены)", "price_213_rub", "RUB"),
    ("price_213", "Склад 213 (цены)", "price_213_usd", "USD"),
    ("price_004", "Склад 004 (цены)", "price_004_rub", "RUB"),
    ("price_004", "Склад 004 (цены)", "price_004_usd", "USD"),
)


def upgrade() -> None:
    """Создаёт `primitive_warehouse_prices`, копирует 6 колонок, удаляет их из `primitives`."""
    for code, name in (
        ("price_208", "Склад 208 (цены)"),
        ("price_213", "Склад 213 (цены)"),
        ("price_004", "Склад 004 (цены)"),
    ):
        op.execute(
            f"INSERT INTO warehouses (code, name, active) "
            f"SELECT '{code}', '{name}', TRUE "
            f"WHERE NOT EXISTS (SELECT 1 FROM warehouses WHERE code = '{code}')"
        )

    op.create_table(
        "primitive_warehouse_prices",
        sa.Column("primitive_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["primitive_id"], ["primitives.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("primitive_id", "warehouse_id", "currency"),
        sa.CheckConstraint("currency IN ('RUB', 'USD')", name="ck_primitive_warehouse_prices_currency"),
    )

    for code, _name, old_column, currency in PRICE_WAREHOUSES:
        op.execute(
            f"INSERT INTO primitive_warehouse_prices (primitive_id, warehouse_id, currency, price) "
            f"SELECT p.id, w.id, '{currency}', p.{old_column} "
            f"FROM primitives p CROSS JOIN warehouses w "
            f"WHERE w.code = '{code}' AND p.{old_column} IS NOT NULL"
        )

    with op.batch_alter_table("primitives", schema=None) as batch_op:
        for name in OLD_PRICE_COLUMNS:
            batch_op.drop_column(name)


def downgrade() -> None:
    """Возвращает `price_*`, восстанавливает значения, удаляет `primitive_warehouse_prices`."""
    with op.batch_alter_table("primitives", schema=None) as batch_op:
        for name in OLD_PRICE_COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Numeric(10, 2), nullable=True))

    for code, _name, old_column, currency in PRICE_WAREHOUSES:
        op.execute(
            f"UPDATE primitives SET {old_column} = ("
            f" SELECT pwp.price FROM primitive_warehouse_prices pwp "
            f" JOIN warehouses w ON w.id = pwp.warehouse_id "
            f" WHERE pwp.primitive_id = primitives.id AND w.code = '{code}' AND pwp.currency = '{currency}')"
        )

    op.drop_table("primitive_warehouse_prices")
