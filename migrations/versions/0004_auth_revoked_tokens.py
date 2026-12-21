"""auth: tabla de tokens revocados para logout.

Revision ID: 0004_auth_revoked_tokens
Revises: 0003_debt_monthly_payment
"""

import sqlalchemy as sa

from alembic import op

revision = "0004_auth_revoked_tokens"
down_revision = "0003_debt_monthly_payment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_revoked_tokens",
        sa.Column("jti", sa.Uuid(), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_auth_revoked_tokens_expires_at", "auth_revoked_tokens", ["expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_auth_revoked_tokens_expires_at", table_name="auth_revoked_tokens")
    op.drop_table("auth_revoked_tokens")
