"""Conservar el saldo a favor inicial y cerrar sesiones al cambiar la contraseña.

Revision ID: 0008_credit_and_sessions
Revises: 0007_receivables
"""

import sqlalchemy as sa

from alembic import op

revision = "0008_credit_and_sessions"
down_revision = "0007_receivables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("session_version", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("users", sa.Column("kept_session_jti", sa.Uuid(), nullable=True))
    op.add_column(
        "debts",
        sa.Column(
            "initial_credit_balance", sa.Numeric(18, 2), nullable=False, server_default="0"
        ),
    )
    # Lo que el saldo a favor actual no debe a los abonos es lo que se capturó al alta.
    op.execute(
        """
        UPDATE debts SET initial_credit_balance = GREATEST(0, credit_balance + (
            SELECT COALESCE(SUM(
                CASE WHEN kind = 'credit_apply' THEN amount ELSE 0 END - overpayment_amount
            ), 0)
            FROM debt_payments
            WHERE debt_payments.debt_id = debts.id AND debt_payments.status = 'active'
        ))
        """
    )


def downgrade() -> None:
    op.drop_column("debts", "initial_credit_balance")
    op.drop_column("users", "kept_session_jti")
    op.drop_column("users", "session_version")
