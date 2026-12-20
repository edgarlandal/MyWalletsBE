"""monthly_payments: montos aplicados de verdad a la deuda, para revertir exacto.

Revision ID: 0006_monthly_payments_applied
Revises: 0005_monthly_payments
"""

import sqlalchemy as sa

from alembic import op

revision = "0006_monthly_payments_applied"
down_revision = "0005_monthly_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    zero = sa.text("0")
    op.add_column(
        "monthly_payment_plans",
        sa.Column("monthly_applied", sa.Numeric(18, 2), nullable=False, server_default=zero),
    )
    for column in ("debt_applied", "monthly_applied"):
        op.add_column(
            "monthly_payment_installments",
            sa.Column(column, sa.Numeric(18, 2), nullable=False, server_default=zero),
        )
    # Mejor aproximación para filas previas: lo pedido (sin piso ni tope conocido).
    op.execute(
        "UPDATE monthly_payment_plans SET monthly_applied = monthly_share WHERE kind <> 'manual'"
    )
    op.execute(
        "UPDATE monthly_payment_installments SET debt_applied = -paid_amount "
        "WHERE status = 'paid'"
    )


def downgrade() -> None:
    for column in ("monthly_applied", "debt_applied"):
        op.drop_column("monthly_payment_installments", column)
    op.drop_column("monthly_payment_plans", "monthly_applied")
