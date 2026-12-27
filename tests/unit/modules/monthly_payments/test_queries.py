from datetime import date
from decimal import Decimal

import pytest
from tests.fakes import FakeUnitOfWork
from tests.unit.modules.monthly_payments.fakes import (
    DEBT_ID,
    OTHER_USER_ID,
    TODAY,
    USER_ID,
    FakeAccountGateway,
    FakeDebtGateway,
    FixedClock,
    InMemoryPlanRepository,
    nu_card,
)

from app.modules.monthly_payments.application.dtos import PaymentInput, PurchasePlanInput
from app.modules.monthly_payments.application.use_cases.cancel_plan import CancelPlanUseCase
from app.modules.monthly_payments.application.use_cases.create_purchase_plan import (
    CreatePurchasePlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.get_calendar import GetCalendarUseCase
from app.modules.monthly_payments.application.use_cases.get_plan import GetPlanUseCase
from app.modules.monthly_payments.application.use_cases.list_plans import ListPlansUseCase
from app.modules.monthly_payments.application.use_cases.pay_installment import (
    PayInstallmentUseCase,
)
from app.modules.monthly_payments.domain.entities import PlanStatus
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)

JANUARY, FEBRUARY, MARCH = date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)


@pytest.fixture
def ctx():
    repo, debts, uow = InMemoryPlanRepository(), FakeDebtGateway(nu_card()), FakeUnitOfWork()
    create = CreatePurchasePlanUseCase(repo, debts, uow, FixedClock())

    def purchase(total: str, term: int):
        return create.execute(
            PurchasePlanInput(USER_ID, DEBT_ID, "Compra", Decimal(total), term, TODAY)
        )

    return repo, debts, uow, purchase


def test_calendar_groups_by_month_and_debt(ctx):
    repo, debts, uow, purchase = ctx
    first = purchase("1200", 2)
    purchase("300", 1)
    PayInstallmentUseCase(repo, debts, FakeAccountGateway(), uow, FixedClock()).execute(
        PaymentInput(USER_ID, first.installments[0].id, TODAY)
    )

    months = GetCalendarUseCase(repo, debts).execute(USER_ID, JANUARY, FEBRUARY, None)

    january = months[0]
    assert january.month == JANUARY
    assert (january.total, january.paid, january.pending) == (
        Decimal("900.00"),
        Decimal("600.00"),
        Decimal("300.00"),
    )
    assert january.debts[0].debt_name == "NU"
    assert len(january.debts[0].entries) == 2
    assert months[1].total == Decimal("600.00")


def test_calendar_includes_empty_months(ctx):
    repo, debts, _, purchase = ctx
    purchase("300", 1)

    months = GetCalendarUseCase(repo, debts).execute(USER_ID, JANUARY, MARCH, None)

    assert [m.month for m in months] == [JANUARY, FEBRUARY, MARCH]
    assert (months[1].total, months[1].debts) == (Decimal("0"), ())


def test_calendar_excludes_cancelled_plans(ctx):
    repo, debts, uow, purchase = ctx
    plan = purchase("300", 1)
    CancelPlanUseCase(repo, debts, uow).execute(USER_ID, plan.id)

    months = GetCalendarUseCase(repo, debts).execute(USER_ID, JANUARY, JANUARY, None)

    assert months[0].total == Decimal("0")


def test_calendar_range_over_24_months_raises(ctx):
    repo, debts, _, _ = ctx

    with pytest.raises(MonthlyPaymentValidationError):
        GetCalendarUseCase(repo, debts).execute(USER_ID, JANUARY, date(2029, 1, 1), None)


def test_calendar_end_before_start_raises(ctx):
    repo, debts, _, _ = ctx

    with pytest.raises(MonthlyPaymentValidationError):
        GetCalendarUseCase(repo, debts).execute(USER_ID, FEBRUARY, JANUARY, None)


def test_list_plans_filters_by_status(ctx):
    repo, debts, uow, purchase = ctx
    kept = purchase("300", 1)
    CancelPlanUseCase(repo, debts, uow).execute(USER_ID, purchase("300", 1).id)

    plans = ListPlansUseCase(repo).execute(USER_ID, DEBT_ID, PlanStatus.ACTIVE)

    assert [p.id for p in plans] == [kept.id]


def test_get_plan_other_user_raises_not_found(ctx):
    repo, _, _, purchase = ctx
    plan = purchase("300", 1)

    assert GetPlanUseCase(repo).execute(USER_ID, plan.id) is plan
    with pytest.raises(MonthlyPaymentNotFoundError):
        GetPlanUseCase(repo).execute(OTHER_USER_ID, plan.id)


def test_calendar_partial_payment_counts_only_what_was_paid(ctx):
    repo, debts, uow, purchase = ctx
    plan = purchase("600", 1)
    PayInstallmentUseCase(repo, debts, FakeAccountGateway(), uow, FixedClock()).execute(
        PaymentInput(USER_ID, plan.installments[0].id, TODAY, Decimal("100"))
    )

    january = GetCalendarUseCase(repo, debts).execute(USER_ID, JANUARY, JANUARY, None)[0]

    assert (january.total, january.paid, january.pending) == (
        Decimal("600.00"),
        Decimal("100"),
        Decimal("500.00"),
    )
