"""Rename debts.installment_amount to monthly_payment (required, >= 0).

Revision ID: 0003_debt_monthly_payment
Revises: 0002_liabilities
"""

import sqlalchemy as sa

from alembic import op

revision = "0003_debt_monthly_payment"
down_revision = "0002_liabilities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("debts", "installment_amount", new_column_name="monthly_payment")
    op.execute("UPDATE debts SET monthly_payment = 0 WHERE monthly_payment IS NULL")
    op.alter_column(
        "debts",
        "monthly_payment",
        existing_type=sa.Numeric(18, 2),
        nullable=False,
        server_default="0",
    )
    op.create_check_constraint("ck_debts_monthly_payment", "debts", "monthly_payment >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_debts_monthly_payment", "debts", type_="check")
    op.alter_column(
        "debts",
        "monthly_payment",
        existing_type=sa.Numeric(18, 2),
        nullable=True,
        server_default=None,
    )
    op.alter_column("debts", "monthly_payment", new_column_name="installment_amount")
