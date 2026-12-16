from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.modules.liabilities.domain.amortization import Installment
from app.modules.liabilities.domain.entities import CycleData, DebtData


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
