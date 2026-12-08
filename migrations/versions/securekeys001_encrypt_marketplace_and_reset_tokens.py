"""Encrypt marketplace keys and hash password-reset tokens.

Revision ID: securekeys001
Revises: w1link00002
Create Date: 2026-12-07

Before running on real data: encrypted backup, verify MARKETPLACE_FERNET_KEY,
and revoke/rotate keys that were previously stored or readable in plaintext.
No secret values are printed by this migration.
"""

from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op
from cryptography.fernet import Fernet, InvalidToken


revision = "securekeys001"
down_revision = "w1link00002"
branch_labels = None
depends_on = None


def _fernet() -> Fernet:
    key = os.environ.get("MARKETPLACE_FERNET_KEY")
    if not key:
        raise RuntimeError("MARKETPLACE_FERNET_KEY is required")
    try:
        return Fernet(key.strip().encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError("MARKETPLACE_FERNET_KEY has invalid format") from error


def _encrypt_marketplace_api_keys() -> None:
    bind = op.get_bind()
    fernet = _fernet()

    rows = bind.execute(
        sa.text(
            "SELECT id, api_key FROM marketplaces "
            "WHERE api_key IS NOT NULL AND api_key <> ''"
        )
    ).mappings().all()

    for row in rows:
        value = row["api_key"]
        if isinstance(value, bytes):
            original = value.decode("utf-8")
        else:
            original = str(value)

        try:
            fernet.decrypt(original.encode("ascii"))
            continue  # already encrypted by this migration / key
        except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError):
            pass

        encrypted = fernet.encrypt(original.encode("utf-8")).decode("ascii")
        check = fernet.decrypt(encrypted.encode("ascii")).decode("utf-8")
        if check != original:
            raise RuntimeError("Fernet round-trip check failed")

        bind.execute(
            sa.text("UPDATE marketplaces SET api_key=:api_key WHERE id=:row_id"),
            {"api_key": encrypted, "row_id": row["id"]},
        )


def _hash_password_reset_tokens() -> None:
    op.execute("DELETE FROM password_reset_tokens")

    with op.batch_alter_table("password_reset_tokens", recreate="always") as batch_op:
        batch_op.alter_column(
            "token",
            new_column_name="token_hash",
            existing_type=sa.String(length=255),
            type_=sa.String(length=64),
            existing_nullable=False,
        )


def upgrade() -> None:
    _encrypt_marketplace_api_keys()
    _hash_password_reset_tokens()


def downgrade() -> None:
    raise RuntimeError(
        "Downgrade is blocked: restoring raw marketplace keys or raw reset tokens is unsafe"
    )
