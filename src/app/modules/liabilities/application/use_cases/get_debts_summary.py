from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.dtos import (
    CardsSummary,
    DebtDetailOutput,
    DebtsSummaryOutput,
    DueItemOutput,
    LoansSummary,
    PeriodSummary,
    SummaryCounts,
)
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import DEFAULT_TIMEZONE, build_details
from app.modules.liabilities.domain.cycles import CycleStatus
from app.modules.liabilities.domain.debt import DebtKind
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork

ACTIVE_STATUS = "active"
WINDOW_DAYS = 30
UPCOMING_LIMIT = 5
PAGE_SIZE = 100
ZERO = Decimal("0")


class GetDebtsSummaryUseCase:
    """Resume saldos, crédito y pagos próximos de todas las deudas activas del usuario."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID) -> DebtsSummaryOutput:
        as_of = self._clock.today(DEFAULT_TIMEZONE)
        with self._uow:
            # build_details crea el ciclo vigente si falta, por eso hay commit.
            details = build_details(
                self._repository, self._clock, user_id, self._active_debts(user_id)
            )
            self._uow.commit()
        return summarize(details, as_of)

    def _active_debts(self, user_id: UUID) -> list[DebtData]:
        debts: list[DebtData] = []
        while True:
            page, total = self._repository.list_debts(
                user_id, None, ACTIVE_STATUS, PAGE_SIZE, len(debts)
            )
            debts += page
            if not page or len(debts) >= total:
                return debts


def summarize(details: list[DebtDetailOutput], as_of: date) -> DebtsSummaryOutput:
    window_end = as_of + timedelta(days=WINDOW_DAYS)
    cards = [d.debt for d in details if d.debt.kind == DebtKind.CREDIT_CARD.value]
    loans = [d.debt for d in details if d.debt.kind != DebtKind.CREDIT_CARD.value]
    items = sorted(
        (due_item(d, as_of) for d in details if d.next_due_date),
        key=lambda item: (not item.overdue, item.due_date),
    )
    pending = [item for item in items if item.overdue or item.due_date >= as_of]
    in_window = [item for item in pending if item.overdue or item.due_date <= window_end]
    missing = sum(
        1 for d in details if d.debt.kind == DebtKind.CREDIT_CARD.value and _lacks_statement(d)
    )
    return DebtsSummaryOutput(
        as_of=as_of,
        counts=SummaryCounts(
            len(cards), len(loans), sum(1 for item in items if item.overdue), missing
        ),
        total_balance=_sum(d.debt.current_balance for d in details),
        credit_balance_total=_sum(d.debt.credit_balance for d in details),
        cards=_cards_summary(cards),
        loans=LoansSummary(
            _sum(d.current_balance for d in loans), _sum(d.monthly_payment for d in loans)
        ),
        this_period=_period_summary(in_window, window_end),
        next_due=pending[0] if pending else None,
        upcoming=in_window[:UPCOMING_LIMIT],
    )


def due_item(detail: DebtDetailOutput, as_of: date) -> DueItemOutput:
    """Proyecta una deuda con fecha de pago; con atrasos, la fecha es la del más antiguo."""
    debt, cycle = detail.debt, detail.cycle
    due_date = detail.next_due_date or as_of
    if detail.overdue_cycles:
        oldest = detail.overdue_cycles[0]
        due_date = oldest.due_date
        # El estado de cuenta nuevo ya incluye lo atrasado: sumar ambos lo contaría dos veces.
        if cycle is None or cycle.minimum_payment is None:
            cycle = oldest
    is_card = debt.kind == DebtKind.CREDIT_CARD.value
    minimum = None
    if is_card and cycle and cycle.minimum_payment is not None:
        minimum = max(cycle.minimum_payment - cycle.total_paid, ZERO)
    no_interest = cycle.remaining_no_interest if is_card and cycle else None
    monthly = None if is_card else debt.monthly_payment
    card_due = no_interest if no_interest is not None else minimum
    return DueItemOutput(
        debt_id=debt.id,
        name=debt.name,
        kind=debt.kind,
        due_date=due_date,
        days_until_due=(due_date - as_of).days,
        minimum_remaining=minimum,
        no_interest_remaining=no_interest,
        monthly_payment=monthly,
        amount_due=(card_due if is_card else monthly) or ZERO,
        cycle_status=(
            CycleStatus.OVERDUE.value
            if detail.overdue_cycles
            else cycle.status if cycle else None
        ),
        is_card=is_card,
        overdue=detail.overdue,
    )


def _lacks_statement(detail: DebtDetailOutput) -> bool:
    return detail.cycle is not None and detail.cycle.minimum_payment is None


def _cards_summary(cards: list[DebtData]) -> CardsSummary:
    balance = _sum(card.current_balance for card in cards)
    limit = _sum(card.credit_limit or ZERO for card in cards)
    return CardsSummary(
        total_balance=balance,
        total_credit_limit=limit,
        available_credit=_sum(card.available_credit or ZERO for card in cards),
        utilization=balance / limit if limit else None,
    )


def _period_summary(in_window: list[DueItemOutput], window_end: date) -> PeriodSummary:
    card_items = [item for item in in_window if item.is_card]
    return PeriodSummary(
        window_end=window_end,
        minimum_remaining_total=_sum(item.minimum_remaining or ZERO for item in card_items),
        no_interest_remaining_total=_sum(item.no_interest_remaining or ZERO for item in card_items),
        loan_payments_total=_sum(
            item.monthly_payment or ZERO for item in in_window if not item.is_card
        ),
    )


def _sum(values: Iterable[Decimal]) -> Decimal:
    return sum(values, ZERO)
