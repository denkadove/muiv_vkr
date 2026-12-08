"""fix price types: price_types + primitive_prices; no price warehouses

Revision ID: m1price00004
Revises: m1price00003
Create Date: 2026-12-07

Исправление `m1price00003`:
- `price_208`, `price_213`, `price_004` НЕ склады, а типы цены примитива;
- `warehouses` остаётся только складами остатков (`ism_spb_tp_73`,`msk_salarevo_278`,`osha_spb_tp_305`,`svh_179`,`bsho_spb_tp_2`);
- `primitive_warehouse_prices` -> `primitive_prices`;
- `warehouse_id` для price_* -> `price_type_id` + `price_types`;
- `primitive_stock` не меняется.
"""
import sqlalchemy as sa
from alembic import op

revision = "m1price00004"
down_revision = "m1price00003"
branch_labels = None
depends_on = None

PRICE_TYPES = (
    ("price_208", "Розничная цена"),
    ("price_213", "Скидочная цена"),
    ("price_004", "Входная цена"),
)

PRICE_WAREHOUSE_CODES = ("price_208", "price_213", "price_004")


def upgrade() -> None:
    """Создаёт `price_types`, `primitive_prices`, переносит `primitive_warehouse_prices`, удаляет price-склады."""
    op.create_table(
        "price_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.bulk_insert(
        sa.table(
            "price_types",
            sa.column("code", sa.String()),
            sa.column("name", sa.String()),
            sa.column("active", sa.Boolean()),
        ),
        [
            {"code": code, "name": name, "active": True}
            for code, name in PRICE_TYPES
        ],
    )

    op.create_table(
        "primitive_prices",
        sa.Column("primitive_id", sa.Integer(), nullable=False),
        sa.Column("price_type_id", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["primitive_id"], ["primitives.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["price_type_id"], ["price_types.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("primitive_id", "price_type_id", "currency"),
        sa.CheckConstraint("currency IN ('RUB', 'USD')", name="ck_primitive_prices_currency"),
    )

    op.execute(
        """
        INSERT INTO primitive_prices (primitive_id, price_type_id, currency, price)
        SELECT pwp.primitive_id, pt.id, pwp.currency, pwp.price
        FROM primitive_warehouse_prices pwp
        JOIN warehouses w ON w.id = pwp.warehouse_id
        JOIN price_types pt ON pt.code = w.code
        WHERE w.code IN ('price_208', 'price_213', 'price_004')
        """
    )

    op.drop_table("primitive_warehouse_prices")

    for code in PRICE_WAREHOUSE_CODES:
        op.execute(f"DELETE FROM warehouses WHERE code = '{code}'")


def downgrade() -> None:
    """Возвращает `m1price00003`: `primitive_warehouse_prices`, price-склады; удаляет `primitive_prices`, `price_types`."""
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

    op.execute(
        """
        INSERT INTO primitive_warehouse_prices (primitive_id, warehouse_id, currency, price)
        SELECT pp.primitive_id, w.id, pp.currency, pp.price
        FROM primitive_prices pp
        JOIN price_types pt ON pt.id = pp.price_type_id
        JOIN warehouses w ON w.code = pt.code
        """
    )

    op.drop_table("primitive_prices")
    op.drop_table("price_types")
