from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.modules.monthly_payments.domain.entities import (
    InstallmentStatus,
    Plan,
    PlanStatus,
    next_monthly_payment,
)
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)
from app.modules.monthly_payments.domain.schedule import PlanKind

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
DEBT_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
PAID_ON = date(2026, 12, 19)


def build(kind: PlanKind = PlanKind.PURCHASE, amounts: list[str] | None = None) -> Plan:
    values = [Decimal(x) for x in (amounts or ["500", "500", "500"])]
    return Plan.build(
        user_id=USER_ID,
        debt_id=DEBT_ID,
        kind=kind,
        description="Televisión",
        principal=sum(values, Decimal("0")),
        charge=Decimal("0"),
        amounts=values,
        first_month=date(2026, 12, 1),
    )


def test_build_numbers_months_from_first_month():
    plan = build()

    assert [i.number for i in plan.installments] == [1, 2, 3]
    assert [i.month for i in plan.installments] == [
        date(2026, 12, 1),
        date(2027, 1, 1),
        date(2027, 2, 1),
    ]
    assert plan.total_to_pay == Decimal("1500")
    assert plan.monthly_share == Decimal("500")


def test_build_rejects_term_over_120():
    with pytest.raises(MonthlyPaymentValidationError):
        build(amounts=["1"] * 121)


def test_build_rejects_blank_description():
    with pytest.raises(MonthlyPaymentValidationError):
        Plan.build(
            user_id=USER_ID,
            debt_id=DEBT_ID,
            kind=PlanKind.MANUAL,
            description="  ",
            principal=Decimal("1"),
            charge=Decimal("0"),
            amounts=[Decimal("1")],
            first_month=date(2026, 12, 1),
        )


def test_build_rejects_non_positive_amount():
    with pytest.raises(MonthlyPaymentValidationError):
        build(amounts=["500", "0"])


def test_pay_records_overpaid_amount():
    installment = build().installments[0]

    installment.pay(Decimal("600"), PAID_ON, None)

    assert installment.status is InstallmentStatus.PAID
    assert installment.paid_amount == Decimal("600")
    assert installment.overpaid_amount == Decimal("100")


def test_pay_twice_raises_conflict():
    installment = build().installments[0]
    installment.pay(Decimal("500"), PAID_ON, None)

    with pytest.raises(MonthlyPaymentConflictError):
        installment.pay(Decimal("500"), PAID_ON, None)


def test_pay_non_positive_amount_raises_validation():
    with pytest.raises(MonthlyPaymentValidationError):
        build().installments[0].pay(Decimal("0"), PAID_ON, None)


def test_unpay_returns_paid_amount_and_resets():
    installment = build().installments[0]
    account_id = uuid4()
    installment.pay(Decimal("600"), PAID_ON, account_id)

    refunded = installment.unpay()

    assert refunded == Decimal("600")
    assert installment.status is InstallmentStatus.PENDING
    assert (installment.paid_amount, installment.overpaid_amount) == (Decimal("0"), Decimal("0"))
    assert (installment.paid_on, installment.source_account_id) == (None, None)


def test_unpay_pending_raises_conflict():
    with pytest.raises(MonthlyPaymentConflictError):
        build().installments[0].unpay()


def test_refresh_status_completes_when_all_paid_and_reopens():
    plan = build(amounts=["500"])
    plan.installments[0].pay(Decimal("500"), PAID_ON, None)

    plan.refresh_status()
    completed = plan.status
    plan.installments[0].unpay()
    plan.refresh_status()

    assert (completed, plan.status) == (PlanStatus.COMPLETED, PlanStatus.ACTIVE)


def test_pending_in_returns_only_pending_of_that_month():
    plan = build()
    plan.installments[1].pay(Decimal("500"), PAID_ON, None)

    assert plan.pending_in(date(2026, 12, 1)) == [plan.installments[0]]
    assert plan.pending_in(date(2027, 1, 1)) == []


def test_cancel_with_paid_installment_raises_conflict():
    plan = build()
    plan.installments[0].pay(Decimal("500"), PAID_ON, None)

    with pytest.raises(MonthlyPaymentConflictError):
        plan.cancel()


def test_cancel_without_payments_marks_cancelled():
    plan = build()

    plan.cancel()

    assert plan.status is PlanStatus.CANCELLED


def test_edit_installment_on_manual_pending_updates_row():
    plan = build(PlanKind.MANUAL)
    target = plan.installments[0]

    plan.edit_installment(target.id, Decimal("450"), date(2027, 3, 1))

    assert (target.amount, target.month) == (Decimal("450"), date(2027, 3, 1))


def test_edit_installment_on_purchase_raises_conflict():
    plan = build(PlanKind.PURCHASE)

    with pytest.raises(MonthlyPaymentConflictError):
        plan.edit_installment(plan.installments[0].id, Decimal("450"), date(2027, 3, 1))


def test_edit_paid_installment_raises_conflict():
    plan = build(PlanKind.MANUAL)
    plan.installments[0].pay(Decimal("500"), PAID_ON, None)

    with pytest.raises(MonthlyPaymentConflictError):
        plan.edit_installment(plan.installments[0].id, Decimal("450"), date(2027, 3, 1))


def test_installment_of_other_plan_raises_not_found():
    with pytest.raises(MonthlyPaymentNotFoundError):
        build().installment(uuid4())


def test_next_monthly_payment_clamps_to_total_debt():
    assert next_monthly_payment(Decimal("2000"), Decimal("500"), Decimal("2100")) == Decimal("2100")
    assert next_monthly_payment(Decimal("300"), Decimal("-500"), Decimal("9000")) == Decimal("0")
    assert next_monthly_payment(Decimal("2000"), Decimal("500"), Decimal("9000")) == Decimal("2500")


def test_cancel_twice_raises_conflict():
    plan = build()
    plan.cancel()

    with pytest.raises(MonthlyPaymentConflictError):
        plan.cancel()


def test_monthly_contribution_is_zero_for_manual():
    assert build(PlanKind.MANUAL).monthly_contribution == Decimal("0")
    assert build(PlanKind.PURCHASE).monthly_contribution == Decimal("500")


def test_ensure_open_rejects_cancelled_plan():
    plan = build()
    plan.cancel()

    with pytest.raises(MonthlyPaymentConflictError):
        plan.ensure_open()
