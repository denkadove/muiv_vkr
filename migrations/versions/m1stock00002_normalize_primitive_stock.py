"""normalize primitive_stock per warehouse; warehouses

Revision ID: m1stock00002
Revises: dropappname0001
Create Date: 2026-12-07

Вариант B:
- создаёт `warehouses` (5 складов);
- создаёт `primitive_stock(primitive_id, warehouse_id, remainder, reserve)`, 1 строка = примитив × склад;
- копирует 10 `remainder_*` колонок из `primitives`;
- удаляет 10 `remainder_*` колонок из `primitives`;
- имена XML-тегов фида `remainder_*` не меняются; маппинг в `services.STOCK_FEED_MAPPING`.
"""
import sqlalchemy as sa
from alembic import op

revision = "m1stock00002"
down_revision = "dropappname0001"
branch_labels = None
depends_on = None

OLD_STOCK_COLUMNS = (
    "remainder_ism_spb_tp_73",
    "remainder_ism_spb_tp_reserve_73",
    "remainder_msk_salarevo_278",
    "remainder_msk_salarevo_reserve_278",
    "remainder_osha_spb_tp_305",
    "remainder_osha_spb_tp_reserve_305",
    "remainder_svh_179",
    "remainder_svh_reserve_179",
    "remainder_bsho_spb_tp_2",
    "remainder_bsho_spb_tp_reserve_2",
)

# code, name, old_remainder_column, old_reserve_column
WAREHOUSES = (
    ("ism_spb_tp_73", "SPB TP", "remainder_ism_spb_tp_73", "remainder_ism_spb_tp_reserve_73"),
    ("msk_salarevo_278", "MSK", "remainder_msk_salarevo_278", "remainder_msk_salarevo_reserve_278"),
    ("osha_spb_tp_305", "SPB OSH", "remainder_osha_spb_tp_305", "remainder_osha_spb_tp_reserve_305"),
    ("svh_179", "SPB SVH", "remainder_svh_179", "remainder_svh_reserve_179"),
    ("bsho_spb_tp_2", "SPB BSHO", "remainder_bsho_spb_tp_2", "remainder_bsho_spb_tp_reserve_2"),
)


def upgrade() -> None:
    """Создаёт `warehouses`, `primitive_stock`, копирует остатки, удаляет `remainder_*` из `primitives`."""
    op.create_table(
        "warehouses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.bulk_insert(
        sa.table(
            "warehouses",
            sa.column("code", sa.String()),
            sa.column("name", sa.String()),
            sa.column("active", sa.Boolean()),
        ),
        [
            {"code": code, "name": name, "active": True}
            for code, name, _rem, _res in WAREHOUSES
        ],
    )

    op.create_table(
        "primitive_stock",
        sa.Column("primitive_id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("remainder", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reserve", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.ForeignKeyConstraint(["primitive_id"], ["primitives.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("primitive_id", "warehouse_id"),
    )

    for code, _name, rem, res in WAREHOUSES:
        op.execute(
            f"INSERT INTO primitive_stock (primitive_id, warehouse_id, remainder, reserve) "
            f"SELECT p.id, w.id, COALESCE(p.{rem}, 0), COALESCE(p.{res}, 0) "
            f"FROM primitives p CROSS JOIN warehouses w WHERE w.code = '{code}'"
        )

    with op.batch_alter_table("primitives", schema=None) as batch_op:
        for name in OLD_STOCK_COLUMNS:
            batch_op.drop_column(name)


def downgrade() -> None:
    """Возвращает `remainder_*`, восстанавливает значения, удаляет `primitive_stock`, `warehouses`."""
    with op.batch_alter_table("primitives", schema=None) as batch_op:
        for name in OLD_STOCK_COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))

    for _code, _name, rem, res in WAREHOUSES:
        code = _code
        op.execute(
            f"UPDATE primitives SET {rem} = ("
            f" SELECT ps.remainder FROM primitive_stock ps "
            f" JOIN warehouses w ON w.id = ps.warehouse_id "
            f" WHERE ps.primitive_id = primitives.id AND w.code = '{code}')"
        )
        op.execute(
            f"UPDATE primitives SET {res} = ("
            f" SELECT ps.reserve FROM primitive_stock ps "
            f" JOIN warehouses w ON w.id = ps.warehouse_id "
            f" WHERE ps.primitive_id = primitives.id AND w.code = '{code}')"
        )

    op.drop_table("primitive_stock")
    op.drop_table("warehouses")
