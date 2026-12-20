from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from tests.fakes import FakeUnitOfWork
from tests.unit.modules.monthly_payments.fakes import (
    DEBT_ID,
    USER_ID,
    FakeDebtGateway,
    FixedClock,
    InMemoryPlanRepository,
    nu_card,
)

from app.modules.monthly_payments.application.dtos import (
    DeferralPlanInput,
    ManualPlanInput,
    PurchasePlanInput,
)
from app.modules.monthly_payments.application.use_cases.create_deferral_plan import (
    CreateDeferralPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_manual_plan import (
    CreateManualPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_purchase_plan import (
    CreatePurchasePlanUseCase,
)
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)
from app.modules.monthly_payments.domain.schedule import ChargeType


@pytest.fixture
def ctx():
    repo, debts, uow = InMemoryPlanRepository(), FakeDebtGateway(nu_card()), FakeUnitOfWork()
    return repo, debts, uow, FixedClock()


def purchase(**overrides: object) -> PurchasePlanInput:
    values: dict[str, object] = {
        "user_id": USER_ID,
        "debt_id": DEBT_ID,
        "description": "Televisión",
        "total": Decimal("1200"),
        "term_months": 3,
        "purchase_date": date(2026, 12, 10),
    }
    values.update(overrides)
    return PurchasePlanInput(**values)  # type: ignore[arg-type]


def test_create_purchase_raises_debt_by_total_and_monthly_by_share(ctx):
    repo, debts, uow, clock = ctx

    plan = CreatePurchasePlanUseCase(repo, debts, uow, clock).execute(purchase())

    debt = debts.debts[DEBT_ID]
    assert (debt.total_debt, debt.monthly_payment) == (Decimal("11200"), Decimal("2400"))
    assert plan.installments[0].month == date(2027, 1, 1)
    assert uow.commits == 1
    assert repo.plans[plan.id] is plan


def test_create_purchase_with_explicit_first_month(ctx):
    repo, debts, uow, clock = ctx

    plan = CreatePurchasePlanUseCase(repo, debts, uow, clock).execute(
        purchase(first_month=date(2026, 12, 1))
    )

    assert plan.installments[0].month == date(2026, 12, 1)


def test_create_purchase_first_month_before_purchase_raises(ctx):
    with pytest.raises(MonthlyPaymentValidationError):
        CreatePurchasePlanUseCase(*ctx).execute(purchase(first_month=date(2026, 11, 1)))


def test_create_purchase_over_credit_limit_does_not_commit(ctx):
    repo, debts, uow, clock = ctx

    with pytest.raises(MonthlyPaymentConflictError):
        CreatePurchasePlanUseCase(repo, debts, uow, clock).execute(purchase(total=Decimal("45000")))

    assert uow.commits == 0
    assert repo.plans == {}
    assert debts.debts[DEBT_ID].total_debt == Decimal("10000")


def test_create_purchase_future_date_raises_validation(ctx):
    with pytest.raises(MonthlyPaymentValidationError):
        CreatePurchasePlanUseCase(*ctx).execute(purchase(purchase_date=date(2026, 12, 20)))


def test_create_deferral_adds_only_charge(ctx):
    repo, debts, uow, clock = ctx
    data = DeferralPlanInput(
        user_id=USER_ID,
        debt_id=DEBT_ID,
        description="Diferido diciembre",
        principal=Decimal("6000"),
        term_months=6,
        charge_type=ChargeType.PERCENT,
        charge_value=Decimal("3"),
    )

    plan = CreateDeferralPlanUseCase(repo, debts, uow, clock).execute(data)

    assert debts.debts[DEBT_ID].total_debt == Decimal("10180")
    assert plan.total_to_pay == Decimal("6180")
    assert plan.charge == Decimal("180.00")
    assert plan.installments[0].month == date(2027, 1, 1)
    assert uow.commits == 1


def test_create_deferral_more_than_debt_raises_validation(ctx):
    repo, debts, uow, clock = ctx
    data = DeferralPlanInput(
        user_id=USER_ID,
        debt_id=DEBT_ID,
        description="Diferido",
        principal=Decimal("10000.01"),
        term_months=3,
        charge_type=ChargeType.AMOUNT,
        charge_value=Decimal("0"),
    )

    with pytest.raises(MonthlyPaymentValidationError):
        CreateDeferralPlanUseCase(repo, debts, uow, clock).execute(data)

    assert (uow.commits, repo.plans) == (0, {})


def test_create_manual_does_not_touch_debt(ctx):
    repo, debts, uow, clock = ctx
    data = ManualPlanInput(
        user_id=USER_ID,
        debt_id=DEBT_ID,
        description="Pagos acordados",
        rows=((date(2027, 2, 1), Decimal("700")), (date(2027, 1, 1), Decimal("500"))),
    )

    plan = CreateManualPlanUseCase(repo, debts, uow, clock).execute(data)

    debt = debts.debts[DEBT_ID]
    assert (debt.total_debt, debt.monthly_payment) == (Decimal("10000"), Decimal("2000"))
    assert [(i.month, i.amount) for i in plan.installments] == [
        (date(2027, 1, 1), Decimal("500")),
        (date(2027, 2, 1), Decimal("700")),
    ]
    assert uow.commits == 1


def test_create_manual_without_rows_raises_validation(ctx):
    data = ManualPlanInput(user_id=USER_ID, debt_id=DEBT_ID, description="x", rows=())

    with pytest.raises(MonthlyPaymentValidationError):
        CreateManualPlanUseCase(*ctx).execute(data)


def test_create_plan_unknown_debt_raises_not_found(ctx):
    with pytest.raises(MonthlyPaymentNotFoundError):
        CreatePurchasePlanUseCase(*ctx).execute(purchase(debt_id=uuid4()))
