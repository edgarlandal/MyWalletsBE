from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DebtData:
    id: UUID
    user_id: UUID
    name: str
    kind: str
    revolving: bool
    issuer_name: str | None
    last_four_digits: str | None
    currency: str
    credit_limit: Decimal | None
    original_amount: Decimal | None
    current_balance: Decimal
    credit_balance: Decimal
    statement_day: int | None
    due_day: int | None
    timezone: str
    ordinary_rate: Decimal | None
    ordinary_rate_unit: str | None
    ordinary_rate_type: str | None
    ordinary_rate_valid_from: date | None
    late_rate: Decimal | None
    late_rate_unit: str | None
    late_rate_type: str | None
    late_rate_valid_from: date | None
    cat: Decimal | None
    term_months: int | None
    amortization_method: str | None
    monthly_payment: Decimal
    payments_made: int
    start_date: date | None
    next_due_date: date | None
    status: str
    notes: str | None
    last_manually_updated_at: datetime
    created_at: datetime
    updated_at: datetime
    version: int

    @property
    def available_credit(self) -> Decimal | None:
        if self.credit_limit is None:
            return None
        return max(Decimal("0"), self.credit_limit - self.current_balance + self.credit_balance)

    @property
    def credit_utilization(self) -> Decimal | None:
        if self.credit_limit is None or self.credit_limit == 0:
            return None
        return self.current_balance / self.credit_limit


@dataclass(frozen=True, slots=True)
class CycleData:
    id: UUID
    debt_id: UUID
    statement_date: date
    due_date: date
    statement_balance: Decimal | None
    minimum_payment: Decimal | None
    no_interest_payment: Decimal | None
    total_paid: Decimal
    remaining_no_interest: Decimal | None
    overpaid_amount: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class PaymentData:
    id: UUID
    debt_id: UUID
    cycle_id: UUID
    amount: Decimal
    paid_on: date
    source_account_id: UUID | None
    installment_plan_id: UUID | None
    kind: str
    status: str
    overpayment_amount: Decimal
    note: str | None
    created_at: datetime
    void_reason: str | None = None


@dataclass(frozen=True, slots=True)
class NotificationData:
    id: UUID
    type: str
    debt_id: UUID
    cycle_id: UUID
    title: str
    message: str
    due_date: date
    status: str
    snoozed_until: date | None
    created_at: datetime
