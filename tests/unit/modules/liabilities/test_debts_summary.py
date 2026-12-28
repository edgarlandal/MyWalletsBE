from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from tests.fakes import FakeUnitOfWork
from tests.unit.modules.liabilities.test_use_cases import (
    TODAY,
    FixedClock,
    cycle_data,
    debt_data,
)

from app.modules.liabilities.application.dtos import DebtDetailOutput
from app.modules.liabilities.application.use_cases.get_debts_summary import (
    GetDebtsSummaryUseCase,
    summarize,
)
from app.modules.liabilities.domain.entities import CycleData, DebtData

NO_STATEMENT = {
    "statement_balance": None,
    "minimum_payment": None,
    "no_interest_payment": None,
    "remaining_no_interest": None,
}


def card(balance: str, limit: str) -> DebtData:
    return replace(
        debt_data(), id=uuid4(), current_balance=Decimal(balance), credit_limit=Decimal(limit)
    )


def loan(balance: str = "15000", monthly: str = "2100", due_in: int = 10) -> DebtData:
    return replace(
        debt_data(),
        id=uuid4(),
        kind="auto_loan",
        revolving=False,
        credit_limit=None,
        statement_day=None,
        due_day=None,
        current_balance=Decimal(balance),
        monthly_payment=Decimal(monthly),
        next_due_date=TODAY + timedelta(days=due_in),
    )


def detail(debt: DebtData, cycle: CycleData | None = None) -> DebtDetailOutput:
    due = cycle.due_date if cycle else debt.next_due_date
    return DebtDetailOutput(debt, cycle, TODAY, None, due)


def test_summarize_no_debts_returns_zeros() -> None:
    result = summarize([], TODAY)

    assert result.total_balance == 0
    assert (result.counts.cards, result.counts.loans) == (0, 0)
    assert result.cards.utilization is None
    assert result.next_due is None
    assert result.upcoming == []
    assert result.this_period.window_end == TODAY + timedelta(days=30)


def test_summarize_cards_and_loan_totals_and_missing_statement() -> None:
    with_statement = detail(card("1000", "5000"), cycle_data())
    without_statement = detail(card("2000", "10000"), replace(cycle_data(), **NO_STATEMENT))

    result = summarize([with_statement, without_statement, detail(loan())], TODAY)

    assert result.total_balance == Decimal("18000")
    assert result.cards.total_credit_limit == Decimal("15000")
    assert result.cards.available_credit == Decimal("12000")
    assert result.cards.utilization == Decimal("0.2")
    assert result.loans.monthly_payment_total == Decimal("2100")
    assert result.counts.missing_statement == 1
    assert result.this_period.minimum_remaining_total == Decimal("100")
    assert result.this_period.no_interest_remaining_total == Decimal("1000")
    assert result.this_period.loan_payments_total == Decimal("2100")
    assert result.next_due is not None and result.next_due.kind == "auto_loan"


def test_summarize_overdue_card_goes_first_with_negative_days() -> None:
    overdue = replace(cycle_data(), due_date=TODAY - timedelta(days=3), status="overdue")

    result = summarize([detail(loan(due_in=1)), detail(card("1000", "5000"), overdue)], TODAY)

    assert result.counts.overdue == 1
    assert result.upcoming[0].overdue
    assert result.next_due is not None
    assert result.next_due.days_until_due == -3
    assert result.next_due.amount_due == Decimal("1000")


def test_summarize_only_loans_utilization_is_none_and_window_filters() -> None:
    result = summarize([detail(loan()), detail(loan(due_in=45)), detail(loan(due_in=-2))], TODAY)

    assert result.cards.utilization is None
    assert result.counts.overdue == 1
    # El vencido sigue contando hasta que se paga; el que vence en 45 días aún no entra.
    assert result.this_period.loan_payments_total == Decimal("4200")
    assert [item.days_until_due for item in result.upcoming] == [-2, 10]
    assert result.upcoming[0].minimum_remaining is None


class PagedRepository:
    def __init__(self, debts: list[DebtData]) -> None:
        self.debts = debts
        self.calls: list[tuple[str | None, int]] = []

    def list_debts(self, user_id, kinds, status, limit, offset):
        self.calls.append((status, offset))
        return self.debts[offset : offset + limit], len(self.debts)

    def get_current_cycle(self, user_id, debt, today):
        return None

    def list_overdue_cycles(self, user_id, today_by_debt):
        return []


def test_get_debts_summary_reads_every_page_of_active_debts_and_commits() -> None:
    repo, uow = PagedRepository([loan() for _ in range(101)]), FakeUnitOfWork()

    result = GetDebtsSummaryUseCase(repo, FixedClock(), uow).execute(debt_data().user_id)

    assert result.counts.loans == 101
    assert repo.calls == [("active", 0), ("active", 100)]
    assert uow.commits == 1
