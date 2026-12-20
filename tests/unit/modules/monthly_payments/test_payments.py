from datetime import date
from decimal import Decimal

import pytest
from tests.fakes import FakeUnitOfWork
from tests.unit.modules.monthly_payments.fakes import (
    ACCOUNT_ID,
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

from app.modules.monthly_payments.application.dtos import (
    DeferralPlanInput,
    ManualPlanInput,
    MonthPaymentInput,
    PaymentInput,
    PurchasePlanInput,
)
from app.modules.monthly_payments.application.use_cases.cancel_plan import CancelPlanUseCase
from app.modules.monthly_payments.application.use_cases.create_deferral_plan import (
    CreateDeferralPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_manual_plan import (
    CreateManualPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_purchase_plan import (
    CreatePurchasePlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.pay_installment import (
    PayInstallmentUseCase,
)
from app.modules.monthly_payments.application.use_cases.pay_month import PayMonthUseCase
from app.modules.monthly_payments.application.use_cases.unpay_installment import (
    UnpayInstallmentUseCase,
)
from app.modules.monthly_payments.application.use_cases.update_installment import (
    UpdateInstallmentUseCase,
)
from app.modules.monthly_payments.domain.entities import InstallmentStatus, Plan, PlanStatus
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)
from app.modules.monthly_payments.domain.schedule import ChargeType

JANUARY = date(2027, 1, 1)


class Ctx:
    def __init__(self, balance: str = "5000") -> None:
        self.repo = InMemoryPlanRepository()
        self.debts = FakeDebtGateway(nu_card())
        self.accounts = FakeAccountGateway({ACCOUNT_ID: Decimal(balance)})
        self.uow = FakeUnitOfWork()
        self.clock = FixedClock()

    def purchase(self, total: str = "1200", term: int = 3) -> Plan:
        data = PurchasePlanInput(
            USER_ID, DEBT_ID, "Televisión", Decimal(total), term, date(2026, 12, 10)
        )
        return CreatePurchasePlanUseCase(self.repo, self.debts, self.uow, self.clock).execute(data)

    def pay(self, installment_id, amount=None, account=None, paid_on=TODAY, user=USER_ID):
        use_case = PayInstallmentUseCase(self.repo, self.debts, self.accounts, self.uow, self.clock)
        return use_case.execute(PaymentInput(user, installment_id, paid_on, amount, account))

    def debt(self):
        return self.debts.debts[DEBT_ID]


@pytest.fixture
def ctx() -> Ctx:
    return Ctx()


def test_pay_installment_lowers_debt_and_withdraws_from_account(ctx):
    plan = ctx.purchase()
    commits = ctx.uow.commits

    ctx.pay(plan.installments[0].id, account=ACCOUNT_ID)

    assert ctx.debt().total_debt == Decimal("10800")
    assert ctx.accounts.balances[ACCOUNT_ID] == Decimal("4600")
    assert ctx.accounts.movements[0][3] == "Mensualidad: Televisión"
    assert ctx.uow.commits == commits + 1


def test_pay_installment_without_account_only_lowers_debt(ctx):
    plan = ctx.purchase()

    ctx.pay(plan.installments[0].id)

    assert ctx.debt().total_debt == Decimal("10800")
    assert ctx.accounts.balances[ACCOUNT_ID] == Decimal("5000")
    assert ctx.accounts.movements == []


def test_pay_installment_insufficient_funds_keeps_debt():
    ctx = Ctx(balance="100")
    plan = ctx.purchase()
    commits = ctx.uow.commits

    with pytest.raises(MonthlyPaymentConflictError):
        ctx.pay(plan.installments[0].id, account=ACCOUNT_ID)

    assert ctx.debt().total_debt == Decimal("11200")
    assert ctx.uow.commits == commits


def test_pay_installment_overpaid_lowers_debt_by_full_amount(ctx):
    plan = ctx.purchase()

    ctx.pay(plan.installments[0].id, amount=Decimal("600"))

    assert ctx.debt().total_debt == Decimal("10600")
    assert plan.installments[0].overpaid_amount == Decimal("200")


def test_pay_installment_never_leaves_negative_debt():
    ctx = Ctx()
    ctx.debts = FakeDebtGateway(nu_card(total_debt=Decimal("0"), monthly_payment=Decimal("0")))
    plan = ctx.purchase()

    ctx.pay(plan.installments[0].id, amount=Decimal("5000"))

    assert ctx.debt().total_debt == Decimal("0")


def test_pay_installment_future_date_raises_validation(ctx):
    plan = ctx.purchase()

    with pytest.raises(MonthlyPaymentValidationError):
        ctx.pay(plan.installments[0].id, paid_on=date(2026, 12, 20))


def test_pay_installment_twice_raises_conflict(ctx):
    plan = ctx.purchase()
    ctx.pay(plan.installments[0].id)

    with pytest.raises(MonthlyPaymentConflictError):
        ctx.pay(plan.installments[0].id)


def test_pay_last_installment_completes_plan_and_lowers_monthly(ctx):
    plan = ctx.purchase(total="400", term=1)
    assert ctx.debt().monthly_payment == Decimal("2400")

    ctx.pay(plan.installments[0].id)

    assert plan.status is PlanStatus.COMPLETED
    assert ctx.debt().monthly_payment == Decimal("2000")
    assert ctx.debt().total_debt == Decimal("10000")


def test_pay_installment_other_user_raises_not_found(ctx):
    plan = ctx.purchase()

    with pytest.raises(MonthlyPaymentNotFoundError):
        ctx.pay(plan.installments[0].id, user=OTHER_USER_ID)


def test_pay_month_pays_all_pending_with_single_withdrawal(ctx):
    first = ctx.purchase(total="1200", term=3)
    second = ctx.purchase(total="300", term=3)

    plans = PayMonthUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
        MonthPaymentInput(USER_ID, DEBT_ID, JANUARY, TODAY, ACCOUNT_ID)
    )

    assert {p.id for p in plans} == {first.id, second.id}
    assert first.installments[0].status is InstallmentStatus.PAID
    assert second.installments[0].status is InstallmentStatus.PAID
    assert ctx.accounts.movements == [
        ("withdraw", ACCOUNT_ID, Decimal("500.00"), "Mensualidades 2027-01")
    ]
    assert ctx.debt().total_debt == Decimal("11000")


def test_pay_month_without_pending_raises_conflict(ctx):
    ctx.purchase()

    with pytest.raises(MonthlyPaymentConflictError):
        PayMonthUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
            MonthPaymentInput(USER_ID, DEBT_ID, date(2030, 1, 1), TODAY)
        )


def test_unpay_restores_debt_and_refunds_account(ctx):
    plan = ctx.purchase(total="400", term=1)
    ctx.pay(plan.installments[0].id, account=ACCOUNT_ID)

    UnpayInstallmentUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
        USER_ID, plan.installments[0].id
    )

    assert ctx.debt().total_debt == Decimal("10400")
    assert ctx.debt().monthly_payment == Decimal("2400")
    assert ctx.accounts.balances[ACCOUNT_ID] == Decimal("5000")
    assert plan.status is PlanStatus.ACTIVE


def test_cancel_purchase_reverts_debt_and_monthly(ctx):
    plan = ctx.purchase()

    CancelPlanUseCase(ctx.repo, ctx.debts, ctx.uow).execute(USER_ID, plan.id)

    assert (ctx.debt().total_debt, ctx.debt().monthly_payment) == (
        Decimal("10000"),
        Decimal("2000"),
    )
    assert plan.status is PlanStatus.CANCELLED


def test_cancel_deferral_reverts_only_charge(ctx):
    plan = CreateDeferralPlanUseCase(ctx.repo, ctx.debts, ctx.uow, ctx.clock).execute(
        DeferralPlanInput(
            USER_ID, DEBT_ID, "Diferido", Decimal("6000"), 6, ChargeType.AMOUNT, Decimal("300")
        )
    )

    CancelPlanUseCase(ctx.repo, ctx.debts, ctx.uow).execute(USER_ID, plan.id)

    assert (ctx.debt().total_debt, ctx.debt().monthly_payment) == (
        Decimal("10000"),
        Decimal("2000"),
    )


def test_cancel_manual_leaves_debt(ctx):
    plan = CreateManualPlanUseCase(ctx.repo, ctx.debts, ctx.uow, ctx.clock).execute(
        ManualPlanInput(USER_ID, DEBT_ID, "Acuerdo", ((JANUARY, Decimal("500")),))
    )

    CancelPlanUseCase(ctx.repo, ctx.debts, ctx.uow).execute(USER_ID, plan.id)

    assert ctx.debt().total_debt == Decimal("10000")


def test_update_installment_on_manual_changes_row(ctx):
    plan = CreateManualPlanUseCase(ctx.repo, ctx.debts, ctx.uow, ctx.clock).execute(
        ManualPlanInput(USER_ID, DEBT_ID, "Acuerdo", ((JANUARY, Decimal("500")),))
    )

    UpdateInstallmentUseCase(ctx.repo, ctx.debts, ctx.uow).execute(
        USER_ID, plan.installments[0].id, Decimal("650"), date(2027, 2, 1)
    )

    assert (plan.installments[0].amount, plan.installments[0].month) == (
        Decimal("650"),
        date(2027, 2, 1),
    )


def test_update_installment_on_purchase_raises_conflict(ctx):
    plan = ctx.purchase()

    with pytest.raises(MonthlyPaymentConflictError):
        UpdateInstallmentUseCase(ctx.repo, ctx.debts, ctx.uow).execute(
            USER_ID, plan.installments[0].id, Decimal("1"), JANUARY
        )


def test_unpay_after_floored_overpay_restores_only_applied_debt(ctx):
    plan = ctx.purchase()  # deuda 11 200
    ctx.pay(plan.installments[0].id, amount=Decimal("20000"))  # piso en 0: se aplicaron 11 200
    assert ctx.debt().total_debt == Decimal("0")

    UnpayInstallmentUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
        USER_ID, plan.installments[0].id
    )

    assert ctx.debt().total_debt == Decimal("11200")


def test_unpay_restores_monthly_payment_lowered_by_clamp(ctx):
    plan = ctx.purchase()  # deuda 11 200, mensual 2 400
    ctx.pay(plan.installments[0].id, amount=Decimal("11000"))  # deuda 200: mensual acotado a 200
    assert ctx.debt().monthly_payment == Decimal("200")

    UnpayInstallmentUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
        USER_ID, plan.installments[0].id
    )

    assert (ctx.debt().total_debt, ctx.debt().monthly_payment) == (
        Decimal("11200"),
        Decimal("2400"),
    )


def test_cancel_deferral_restores_monthly_payment_clamped_at_creation():
    ctx = Ctx()
    ctx.debts = FakeDebtGateway(nu_card(total_debt=Decimal("1000"), monthly_payment=Decimal("800")))
    plan = CreateDeferralPlanUseCase(ctx.repo, ctx.debts, ctx.uow, ctx.clock).execute(
        DeferralPlanInput(
            USER_ID, DEBT_ID, "Diferido", Decimal("1000"), 1, ChargeType.AMOUNT, Decimal("0")
        )
    )
    assert ctx.debt().monthly_payment == Decimal("1000")  # 800 + 1000 acotado a la deuda

    CancelPlanUseCase(ctx.repo, ctx.debts, ctx.uow).execute(USER_ID, plan.id)

    assert ctx.debt().monthly_payment == Decimal("800")


class _LoggingRepo(InMemoryPlanRepository):
    def __init__(self, log: list[str]) -> None:
        super().__init__()
        self.log = log

    def get(self, user_id, plan_id):
        self.log.append("load")
        return super().get(user_id, plan_id)

    def get_by_installment(self, user_id, installment_id):
        self.log.append("load")
        return super().get_by_installment(user_id, installment_id)


class _LoggingDebts(FakeDebtGateway):
    def __init__(self, log: list[str]) -> None:
        super().__init__(nu_card())
        self.log = log

    def get_for_update(self, user_id, debt_id):
        self.log.append("lock")
        return super().get_for_update(user_id, debt_id)


@pytest.mark.parametrize("action", ["pay", "unpay", "cancel", "update"])
def test_mutations_lock_debt_before_reading_plan(action):
    # Leer el plan antes del bloqueo permite que dos solicitudes simultáneas paguen dos veces.
    log: list[str] = []
    ctx = Ctx()
    ctx.repo, ctx.debts = _LoggingRepo(log), _LoggingDebts(log)
    plan = CreateManualPlanUseCase(ctx.repo, ctx.debts, ctx.uow, ctx.clock).execute(
        ManualPlanInput(USER_ID, DEBT_ID, "Acuerdo", ((JANUARY, Decimal("500")),))
    )
    row = plan.installments[0].id
    if action == "unpay":
        ctx.pay(row)
    log.clear()

    if action == "pay":
        ctx.pay(row)
    elif action == "unpay":
        UnpayInstallmentUseCase(ctx.repo, ctx.debts, ctx.accounts, ctx.uow, ctx.clock).execute(
            USER_ID, row
        )
    elif action == "cancel":
        CancelPlanUseCase(ctx.repo, ctx.debts, ctx.uow).execute(USER_ID, plan.id)
    else:
        UpdateInstallmentUseCase(ctx.repo, ctx.debts, ctx.uow).execute(
            USER_ID, row, Decimal("650"), JANUARY
        )

    assert log[0] == "lock"
