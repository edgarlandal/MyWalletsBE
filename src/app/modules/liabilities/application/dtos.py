from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.domain.cycles import CycleStatus
from app.modules.liabilities.domain.entities import CycleData, DebtData
from app.shared.domain.amortization import Installment


@dataclass(frozen=True, slots=True)
class ListDebtsQuery:
    kinds: Collection[str] | None
    status: str | None
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class StatementInput:
    statement_balance: Decimal
    minimum_payment: Decimal
    no_interest_payment: Decimal


@dataclass(frozen=True, slots=True)
class DebtDetailOutput:
    """Deuda con su ciclo vigente y fechas próximas calculadas al día local."""

    debt: DebtData
    cycle: CycleData | None
    today: date
    next_statement_date: date | None
    next_due_date: date | None
    # Ciclos anteriores al vigente con el mínimo sin cubrir.
    overdue_cycles: list[CycleData] = field(default_factory=list)

    @property
    def overdue(self) -> bool:
        if self.overdue_cycles:
            return True
        if self.cycle:
            return self.cycle.status == CycleStatus.OVERDUE.value
        return (
            self.debt.status == "active"
            and self.debt.current_balance > 0
            and self.next_due_date is not None
            and self.next_due_date < self.today
        )

    @property
    def days_until_statement(self) -> int | None:
        return (self.next_statement_date - self.today).days if self.next_statement_date else None

    @property
    def days_until_due(self) -> int | None:
        return (self.next_due_date - self.today).days if self.next_due_date else None


@dataclass(frozen=True, slots=True)
class DebtPageOutput:
    items: list[DebtDetailOutput]
    total: int
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class AmortizationOutput:
    items: list[Installment]
    missing: list[str]
    assumptions: list[str]


@dataclass(frozen=True, slots=True)
class DueItemOutput:
    """Deuda con fecha de pago, vista desde la fecha del resumen."""

    debt_id: UUID
    name: str
    kind: str
    due_date: date
    days_until_due: int
    minimum_remaining: Decimal | None
    no_interest_remaining: Decimal | None
    monthly_payment: Decimal | None
    amount_due: Decimal
    cycle_status: str | None
    is_card: bool
    overdue: bool


@dataclass(frozen=True, slots=True)
class SummaryCounts:
    cards: int
    loans: int
    overdue: int
    missing_statement: int


@dataclass(frozen=True, slots=True)
class CardsSummary:
    total_balance: Decimal
    total_credit_limit: Decimal
    available_credit: Decimal
    utilization: Decimal | None


@dataclass(frozen=True, slots=True)
class LoansSummary:
    total_balance: Decimal
    monthly_payment_total: Decimal


@dataclass(frozen=True, slots=True)
class PeriodSummary:
    window_end: date
    minimum_remaining_total: Decimal
    no_interest_remaining_total: Decimal
    loan_payments_total: Decimal


@dataclass(frozen=True, slots=True)
class DebtsSummaryOutput:
    as_of: date
    counts: SummaryCounts
    total_balance: Decimal
    credit_balance_total: Decimal
    cards: CardsSummary
    loans: LoansSummary
    this_period: PeriodSummary
    next_due: DueItemOutput | None
    upcoming: list[DueItemOutput]
