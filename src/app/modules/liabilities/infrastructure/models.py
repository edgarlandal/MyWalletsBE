from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.base_model import Base


class DebtRecord(Base):
    __tablename__ = "debts"
    __table_args__ = (
        CheckConstraint(
            "current_balance >= 0 AND credit_balance >= 0", name="ck_debts_nonnegative_balances"
        ),
        CheckConstraint("credit_limit IS NULL OR credit_limit > 0", name="ck_debts_positive_limit"),
        CheckConstraint("monthly_payment >= 0", name="ck_debts_monthly_payment"),
        CheckConstraint(
            "statement_day IS NULL OR statement_day BETWEEN 1 AND 31", name="ck_debts_statement_day"
        ),
        CheckConstraint("due_day IS NULL OR due_day BETWEEN 1 AND 31", name="ck_debts_due_day"),
        CheckConstraint("status IN ('active', 'archived', 'settled')", name="ck_debts_status"),
        CheckConstraint(
            "kind IN ('credit_card', 'personal_loan', 'auto_loan', 'mortgage', 'other')",
            name="ck_debts_kind",
        ),
        Index("ix_debts_user_status", "user_id", "status"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_debts_owner_idempotency"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    idempotency_signature: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(32))
    revolving: Mapped[bool] = mapped_column(Boolean, default=False)
    issuer_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_four_digits: Mapped[str | None] = mapped_column(String(4), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="MXN")
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    current_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    # Saldo a favor capturado al alta; credit_balance se recalcula a partir de él y los abonos.
    initial_credit_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    credit_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    statement_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    due_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="America/Mexico_City")
    ordinary_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 8), nullable=True)
    ordinary_rate_unit: Mapped[str | None] = mapped_column(String(12), nullable=True)
    ordinary_rate_type: Mapped[str | None] = mapped_column(String(12), nullable=True)
    ordinary_rate_valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    late_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 8), nullable=True)
    late_rate_unit: Mapped[str | None] = mapped_column(String(12), nullable=True)
    late_rate_type: Mapped[str | None] = mapped_column(String(12), nullable=True)
    late_rate_valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    cat: Mapped[Decimal | None] = mapped_column(Numeric(12, 8), nullable=True)
    term_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amortization_method: Mapped[str | None] = mapped_column(String(24), nullable=True)
    monthly_payment: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    payments_made: Mapped[int] = mapped_column(Integer, default=0)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    last_manually_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    version: Mapped[int] = mapped_column(Integer, default=1)


class BillingCycleRecord(Base):
    __tablename__ = "billing_cycles"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "debt_id", "statement_date", name="uq_billing_cycles_owner_debt_date"
        ),
        CheckConstraint("due_date > statement_date", name="ck_cycles_due_after_statement"),
        CheckConstraint(
            "statement_balance IS NULL OR statement_balance >= 0",
            name="ck_cycles_balance_nonnegative",
        ),
        CheckConstraint(
            "minimum_payment IS NULL OR no_interest_payment IS NULL "
            "OR minimum_payment <= no_interest_payment",
            name="ck_cycles_payment_thresholds",
        ),
        Index("ix_cycles_debt_due", "debt_id", "due_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    statement_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    statement_balance: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    minimum_payment: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    no_interest_payment: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class DebtPaymentRecord(Base):
    __tablename__ = "debt_payments"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "debt_id", "idempotency_key", name="uq_debt_payment_idempotency"
        ),
        CheckConstraint("amount > 0", name="ck_debt_payments_positive_amount"),
        CheckConstraint(
            "kind IN ('regular', 'extra', 'installment', 'credit_apply')",
            name="ck_debt_payments_kind",
        ),
        CheckConstraint("status IN ('active', 'voided')", name="ck_debt_payments_status"),
        Index("ix_debt_payments_cycle_active", "cycle_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    cycle_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("billing_cycles.id", ondelete="RESTRICT"), index=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(128))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    paid_on: Mapped[date] = mapped_column(Date)
    source_account_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    installment_plan_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("installment_plans.id", ondelete="RESTRICT"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), default="regular")
    status: Mapped[str] = mapped_column(String(16), default="active")
    overpayment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class DebtAuditRecord(Base):
    __tablename__ = "debt_audit_logs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[UUID] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(32))
    details: Mapped[dict[str, str | int | None]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


# Tabla retirada: solo existe por la llave foránea de debt_payments.installment_plan_id.
class InstallmentPlanRecord(Base):
    __tablename__ = "installment_plans"
    __table_args__ = (
        CheckConstraint(
            "original_amount > 0 AND installment_amount > 0 AND term_months > 0",
            name="ck_installment_plan_positive_terms",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    original_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    installment_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    term_months: Mapped[int] = mapped_column(Integer)
    payments_made: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class ReminderSettingsRecord(Base):
    __tablename__ = "debt_reminder_settings"
    __table_args__ = (UniqueConstraint("user_id", "debt_id", name="uq_debt_reminders_owner_debt"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    statement_offsets: Mapped[list[int]] = mapped_column(JSON, default=lambda: [7, 3, 1, 0])
    due_offsets: Mapped[list[int]] = mapped_column(JSON, default=lambda: [7, 3, 1, 0])
    high_utilization_threshold: Mapped[Decimal | None] = mapped_column(Numeric(6, 5), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class DebtNotificationRecord(Base):
    __tablename__ = "debt_notifications"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "debt_id",
            "cycle_id",
            "type",
            "offset_days",
            name="uq_debt_notification_idempotency",
        ),
        Index("ix_debt_notifications_owner_status", "user_id", "status"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'read', 'dismissed')",
            name="ck_debt_notifications_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    debt_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("debts.id", ondelete="CASCADE"), index=True
    )
    cycle_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("billing_cycles.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(32))
    offset_days: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(500))
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    snoozed_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
