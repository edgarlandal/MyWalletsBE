"""Claves de idempotencia para altas de cuentas, movimientos, planes y Me deben.

Revision ID: 0009_idempotency_keys
Revises: 0008_credit_and_sessions
"""

import sqlalchemy as sa

from alembic import op

revision = "0009_idempotency_keys"
down_revision = "0008_credit_and_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "idempotency_keys",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("response", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
