from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.monthly_payments.domain.repositories import CalendarEntry
from app.modules.monthly_payments.domain.schedule import ChargeType, InterestMethod


@dataclass(frozen=True, slots=True)
class ManualPlanInput:
    user_id: UUID
    debt_id: UUID
    description: str
    rows: tuple[tuple[date, Decimal], ...]


@dataclass(frozen=True, slots=True)
class PurchasePlanInput:
    user_id: UUID
    debt_id: UUID
    description: str
    total: Decimal
    term_months: int
    purchase_date: date
    annual_rate: Decimal = Decimal("0")
    method: InterestMethod | None = None
    first_month: date | None = None


@dataclass(frozen=True, slots=True)
class DeferralPlanInput:
    user_id: UUID
    debt_id: UUID
    description: str
    principal: Decimal
    term_months: int
    charge_type: ChargeType
    charge_value: Decimal
    first_month: date | None = None


@dataclass(frozen=True, slots=True)
class PaymentInput:
    user_id: UUID
    installment_id: UUID
    paid_on: date
    amount: Decimal | None = None
    source_account_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class SettleInput:
    amount: Decimal
    paid_on: date
    account_id: UUID | None


@dataclass(frozen=True, slots=True)
class MonthPaymentInput:
    user_id: UUID
    debt_id: UUID
    month: date
    paid_on: date
    source_account_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class CalendarDebtOutput:
    debt_id: UUID
    debt_name: str
    total: Decimal
    paid: Decimal
    entries: tuple[CalendarEntry, ...]


@dataclass(frozen=True, slots=True)
class CalendarMonthOutput:
    month: date
    total: Decimal
    paid: Decimal
    pending: Decimal
    debts: tuple[CalendarDebtOutput, ...]
