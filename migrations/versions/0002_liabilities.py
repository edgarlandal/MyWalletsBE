"""Add debts, billing cycles, payments, audit, reminders and notifications.

Revision ID: 0002_liabilities
Revises: 0001_initial
"""

import sqlalchemy as sa

from alembic import op

revision = "0002_liabilities"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "debts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128)),
        sa.Column("idempotency_signature", sa.String(64)),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("revolving", sa.Boolean(), nullable=False),
        sa.Column("issuer_name", sa.String(120)),
        sa.Column("last_four_digits", sa.String(4)),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("credit_limit", sa.Numeric(18, 2)),
        sa.Column("original_amount", sa.Numeric(18, 2)),
        sa.Column("current_balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("credit_balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("statement_day", sa.Integer()),
        sa.Column("due_day", sa.Integer()),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("ordinary_rate", sa.Numeric(12, 8)),
        sa.Column("ordinary_rate_unit", sa.String(12)),
        sa.Column("ordinary_rate_type", sa.String(12)),
        sa.Column("ordinary_rate_valid_from", sa.Date()),
        sa.Column("late_rate", sa.Numeric(12, 8)),
        sa.Column("late_rate_unit", sa.String(12)),
        sa.Column("late_rate_type", sa.String(12)),
        sa.Column("late_rate_valid_from", sa.Date()),
        sa.Column("cat", sa.Numeric(12, 8)),
        sa.Column("term_months", sa.Integer()),
        sa.Column("amortization_method", sa.String(24)),
        sa.Column("installment_amount", sa.Numeric(18, 2)),
        sa.Column("payments_made", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date()),
        sa.Column("next_due_date", sa.Date()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("notes", sa.String(1000)),
        sa.Column("last_manually_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "current_balance >= 0 AND credit_balance >= 0", name="ck_debts_nonnegative_balances"
        ),
        sa.CheckConstraint(
            "credit_limit IS NULL OR credit_limit > 0", name="ck_debts_positive_limit"
        ),
        sa.CheckConstraint(
            "statement_day IS NULL OR statement_day BETWEEN 1 AND 31", name="ck_debts_statement_day"
        ),
        sa.CheckConstraint("due_day IS NULL OR due_day BETWEEN 1 AND 31", name="ck_debts_due_day"),
        sa.CheckConstraint("status IN ('active', 'archived', 'settled')", name="ck_debts_status"),
        sa.CheckConstraint(
            "kind IN ('credit_card', 'personal_loan', 'auto_loan', 'mortgage', 'other')",
            name="ck_debts_kind",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_debts_owner_idempotency"),
    )
    op.create_index("ix_debts_user_id", "debts", ["user_id"])
    op.create_index("ix_debts_user_status", "debts", ["user_id", "status"])
    op.create_table(
        "billing_cycles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("statement_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("statement_balance", sa.Numeric(18, 2)),
        sa.Column("minimum_payment", sa.Numeric(18, 2)),
        sa.Column("no_interest_payment", sa.Numeric(18, 2)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("due_date > statement_date", name="ck_cycles_due_after_statement"),
        sa.CheckConstraint(
            "statement_balance IS NULL OR statement_balance >= 0",
            name="ck_cycles_balance_nonnegative",
        ),
        sa.CheckConstraint(
            "minimum_payment IS NULL OR no_interest_payment IS NULL "
            "OR minimum_payment <= no_interest_payment",
            name="ck_cycles_payment_thresholds",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "debt_id", "statement_date", name="uq_billing_cycles_owner_debt_date"
        ),
    )
    op.create_index("ix_billing_cycles_user_id", "billing_cycles", ["user_id"])
    op.create_index("ix_billing_cycles_debt_id", "billing_cycles", ["debt_id"])
    op.create_index("ix_cycles_debt_due", "billing_cycles", ["debt_id", "due_date"])
    op.create_table(
        "debt_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("source_account_id", sa.Uuid()),
        sa.Column("installment_plan_id", sa.Uuid()),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("overpayment_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("void_reason", sa.String(240)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_debt_payments_positive_amount"),
        sa.CheckConstraint(
            "kind IN ('regular', 'extra', 'installment', 'credit_apply')",
            name="ck_debt_payments_kind",
        ),
        sa.CheckConstraint("status IN ('active', 'voided')", name="ck_debt_payments_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cycle_id"], ["billing_cycles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "debt_id", "idempotency_key", name="uq_debt_payment_idempotency"
        ),
    )
    op.create_index("ix_debt_payments_user_id", "debt_payments", ["user_id"])
    op.create_index("ix_debt_payments_debt_id", "debt_payments", ["debt_id"])
    op.create_index("ix_debt_payments_cycle_id", "debt_payments", ["cycle_id"])
    op.create_index("ix_debt_payments_cycle_active", "debt_payments", ["cycle_id", "status"])
    op.create_table(
        "debt_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_debt_audit_logs_user_id", "debt_audit_logs", ["user_id"])
    op.create_index("ix_debt_audit_logs_debt_id", "debt_audit_logs", ["debt_id"])
    op.create_table(
        "installment_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("original_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("installment_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("term_months", sa.Integer(), nullable=False),
        sa.Column("payments_made", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "original_amount > 0 AND installment_amount > 0 AND term_months > 0",
            name="ck_installment_plan_positive_terms",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_installment_plans_user_id", "installment_plans", ["user_id"])
    op.create_index("ix_installment_plans_debt_id", "installment_plans", ["debt_id"])
    op.create_foreign_key(
        "fk_debt_payment_installment_plan",
        "debt_payments",
        "installment_plans",
        ["installment_plan_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_table(
        "debt_reminder_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("statement_offsets", sa.JSON(), nullable=False),
        sa.Column("due_offsets", sa.JSON(), nullable=False),
        sa.Column("high_utilization_threshold", sa.Numeric(6, 5)),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "debt_id", name="uq_debt_reminders_owner_debt"),
    )
    op.create_index("ix_debt_reminder_settings_user_id", "debt_reminder_settings", ["user_id"])
    op.create_index("ix_debt_reminder_settings_debt_id", "debt_reminder_settings", ["debt_id"])
    op.create_table(
        "debt_notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("debt_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(32), nullable=False),
        sa.Column("offset_days", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("snoozed_until", sa.Date()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'read', 'dismissed')",
            name="ck_debt_notifications_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["debt_id"], ["debts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cycle_id"], ["billing_cycles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "debt_id",
            "cycle_id",
            "type",
            "offset_days",
            name="uq_debt_notification_idempotency",
        ),
    )
    op.create_index("ix_debt_notifications_user_id", "debt_notifications", ["user_id"])
    op.create_index("ix_debt_notifications_debt_id", "debt_notifications", ["debt_id"])
    op.create_index("ix_debt_notifications_cycle_id", "debt_notifications", ["cycle_id"])
    op.create_index(
        "ix_debt_notifications_owner_status", "debt_notifications", ["user_id", "status"]
    )


def downgrade() -> None:
    op.drop_table("debt_notifications")
    op.drop_table("debt_reminder_settings")
    op.drop_table("debt_audit_logs")
    op.drop_table("debt_payments")
    op.drop_table("installment_plans")
    op.drop_table("billing_cycles")
    op.drop_table("debts")
