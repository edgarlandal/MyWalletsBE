"""receivables: lo que otras personas le deben al usuario.

Revision ID: 0007_receivables
Revises: 0006_monthly_payments_applied
"""

import sqlalchemy as sa

from alembic import op

revision = "0007_receivables"
down_revision = "0006_monthly_payments_applied"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "receivables",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("debtor", sa.String(120), nullable=False),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_receivables_amount"),
        sa.CheckConstraint(
            "paid_amount >= 0 AND paid_amount <= amount", name="ck_receivables_paid"
        ),
    )
    op.create_index("ix_receivables_user_id", "receivables", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_receivables_user_id", table_name="receivables")
    op.drop_table("receivables")
