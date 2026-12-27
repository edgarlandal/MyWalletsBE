"""monthly_payments: planes y renglones mensuales.

Revision ID: 0005_monthly_payments
Revises: 0004_auth_revoked_tokens
"""

import sqlalchemy as sa

from alembic import op

revision = "0005_monthly_payments"
down_revision = "0004_auth_revoked_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monthly_payment_plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "debt_id", sa.Uuid(), sa.ForeignKey("debts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("description", sa.String(120), nullable=False),
        sa.Column("principal", sa.Numeric(18, 2), nullable=False),
        sa.Column("charge", sa.Numeric(18, 2), nullable=False),
        sa.Column("term_months", sa.Integer(), nullable=False),
        sa.Column("monthly_share", sa.Numeric(18, 2), nullable=False),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("annual_rate", sa.Numeric(9, 4), nullable=True),
        sa.Column("method", sa.String(8), nullable=True),
        sa.Column("charge_type", sa.String(8), nullable=True),
        sa.Column("charge_value", sa.Numeric(18, 4), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('manual', 'purchase', 'deferral')", name="ck_mp_plans_kind"),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'cancelled')", name="ck_mp_plans_status"
        ),
        sa.CheckConstraint("term_months BETWEEN 1 AND 120", name="ck_mp_plans_term"),
        sa.CheckConstraint("principal > 0 AND charge >= 0", name="ck_mp_plans_amounts"),
    )
    op.create_index("ix_mp_plans_owner_debt", "monthly_payment_plans", ["user_id", "debt_id"])
    op.create_table(
        "monthly_payment_installments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "plan_id",
            sa.Uuid(),
            sa.ForeignKey("monthly_payment_plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("overpaid_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column("source_account_id", sa.Uuid(), nullable=True),
        sa.UniqueConstraint("plan_id", "number", name="uq_mp_installments_plan_number"),
        sa.CheckConstraint("amount > 0", name="ck_mp_installments_amount"),
        sa.CheckConstraint(
            "paid_amount >= 0 AND overpaid_amount >= 0", name="ck_mp_installments_paid"
        ),
        sa.CheckConstraint("status IN ('pending', 'paid')", name="ck_mp_installments_status"),
    )
    op.create_index(
        "ix_monthly_payment_installments_plan_id", "monthly_payment_installments", ["plan_id"]
    )
    op.create_index(
        "ix_mp_installments_owner_month", "monthly_payment_installments", ["user_id", "month"]
    )


def downgrade() -> None:
    op.drop_index("ix_mp_installments_owner_month", table_name="monthly_payment_installments")
    op.drop_index(
        "ix_monthly_payment_installments_plan_id", table_name="monthly_payment_installments"
    )
    op.drop_table("monthly_payment_installments")
    op.drop_index("ix_mp_plans_owner_debt", table_name="monthly_payment_plans")
    op.drop_table("monthly_payment_plans")
