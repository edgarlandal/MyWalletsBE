from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.infrastructure.base_model import Base


def _now() -> datetime:
    return datetime.now(UTC)


class MonthlyPaymentPlanModel(Base):
    __tablename__ = "monthly_payment_plans"
    __table_args__ = (
        CheckConstraint("kind IN ('manual', 'purchase', 'deferral')", name="ck_mp_plans_kind"),
        CheckConstraint(
            "status IN ('active', 'completed', 'cancelled')", name="ck_mp_plans_status"
        ),
        CheckConstraint("term_months BETWEEN 1 AND 120", name="ck_mp_plans_term"),
        CheckConstraint("principal > 0 AND charge >= 0", name="ck_mp_plans_amounts"),
        Index("ix_mp_plans_owner_debt", "user_id", "debt_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    # FK de BD a Deudas (documentada en el spec); sin relationship() entre módulos.
    debt_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("debts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    description: Mapped[str] = mapped_column(String(120))
    principal: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    charge: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    term_months: Mapped[int] = mapped_column(Integer)
    monthly_share: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    annual_rate: Mapped[Decimal | None] = mapped_column(Numeric(9, 4), nullable=True)
    method: Mapped[str | None] = mapped_column(String(8), nullable=True)
    charge_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    charge_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    monthly_applied: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
    installments: Mapped[list["MonthlyPaymentInstallmentModel"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="MonthlyPaymentInstallmentModel.number",
    )


class MonthlyPaymentInstallmentModel(Base):
    __tablename__ = "monthly_payment_installments"
    __table_args__ = (
        UniqueConstraint("plan_id", "number", name="uq_mp_installments_plan_number"),
        CheckConstraint("amount > 0", name="ck_mp_installments_amount"),
        CheckConstraint(
            "paid_amount >= 0 AND overpaid_amount >= 0", name="ck_mp_installments_paid"
        ),
        CheckConstraint("status IN ('pending', 'paid')", name="ck_mp_installments_status"),
        Index("ix_mp_installments_owner_month", "user_id", "month"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("monthly_payment_plans.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    month: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    overpaid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Sin FK: la cuenta vive en Mi dinero y solo se toca vía su public_api.
    source_account_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    debt_applied: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    monthly_applied: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    plan: Mapped[MonthlyPaymentPlanModel] = relationship(back_populates="installments")
