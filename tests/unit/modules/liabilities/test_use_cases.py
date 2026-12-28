from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from tests.fakes import FakeUnitOfWork

from app.modules.liabilities.application.use_cases.register_payment import RegisterPaymentUseCase
from app.modules.liabilities.domain.entities import CycleData, DebtData, PaymentData
from app.modules.liabilities.domain.exceptions import LiabilityValidationError

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
DEBT_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
CYCLE_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
PAYMENT_ID = UUID("dddddddd-dddd-dddd-dddd-dddddddddddd")
TODAY = date(2026, 12, 13)


def debt_data() -> DebtData:
    now = datetime(2026, 12, 13, tzinfo=UTC)
    return DebtData(
        id=DEBT_ID,
        user_id=USER_ID,
        name="Tarjeta",
        kind="credit_card",
        revolving=True,
        issuer_name=None,
        last_four_digits=None,
        currency="MXN",
        credit_limit=Decimal("5000"),
        original_amount=None,
        current_balance=Decimal("1000"),
        credit_balance=Decimal("0"),
        statement_day=10,
        due_day=30,
        timezone="America/Mexico_City",
        ordinary_rate=None,
        ordinary_rate_unit=None,
        ordinary_rate_type=None,
        ordinary_rate_valid_from=None,
        late_rate=None,
        late_rate_unit=None,
        late_rate_type=None,
        late_rate_valid_from=None,
        cat=None,
        term_months=None,
        amortization_method=None,
        monthly_payment=Decimal("0"),
        payments_made=0,
        start_date=None,
        next_due_date=None,
        status="active",
        notes=None,
        last_manually_updated_at=now,
        created_at=now,
        updated_at=now,
        version=1,
    )


def cycle_data() -> CycleData:
    return CycleData(
        CYCLE_ID,
        DEBT_ID,
        date(2026, 12, 10),
        date(2026, 12, 30),
        Decimal("1000"),
        Decimal("100"),
        Decimal("1000"),
        Decimal("0"),
        Decimal("1000"),
        Decimal("0"),
        "open_to_pay",
    )


class FixedClock:
    def today(self, timezone_name: str) -> date:
        return TODAY


class FakeRepository:
    def __init__(self) -> None:
        self.debt = debt_data()
        self.registered = False

    def get_debt(self, user_id, debt_id, lock=False):
        return self.debt if (user_id, debt_id) == (USER_ID, DEBT_ID) else None

    def list_overdue_cycles(self, user_id, today_by_debt):
        return []

    def list_cycles(self, user_id, debt_id, today):
        return [cycle_data()]

    def register_payment(self, user_id, debt, cycle, values, idempotency_key):
        self.registered = True
        return PaymentData(
            PAYMENT_ID,
            DEBT_ID,
            CYCLE_ID,
            Decimal(str(values["amount"])),
            values["paid_on"],
            None,
            None,
            "regular",
            "active",
            Decimal("0"),
            None,
            datetime(2026, 12, 13, tzinfo=UTC),
        )


def test_register_payment_delegates_valid_non_future_payment():
    repository = FakeRepository()
    uow = FakeUnitOfWork()
    use_case = RegisterPaymentUseCase(repository, FixedClock(), uow)

    payment = use_case.execute(
        USER_ID,
        DEBT_ID,
        CYCLE_ID,
        {"amount": Decimal("250"), "paid_on": TODAY},
        "idem-key-0001",
    )

    assert payment.amount == Decimal("250")
    assert repository.registered is True
    assert uow.commits == 1


def test_register_payment_rejects_future_dates_before_persistence():
    repository = FakeRepository()
    uow = FakeUnitOfWork()
    use_case = RegisterPaymentUseCase(repository, FixedClock(), uow)

    with pytest.raises(LiabilityValidationError, match="no puede ser futura"):
        use_case.execute(
            USER_ID,
            DEBT_ID,
            CYCLE_ID,
            {"amount": Decimal("250"), "paid_on": date(2026, 12, 14)},
            "idem-key-0002",
        )

    assert repository.registered is False
    assert (uow.commits, uow.rollbacks) == (0, 1)


def test_debt_data_reports_available_credit_with_credit_balance():
    debt = replace(debt_data(), credit_balance=Decimal("200"))

    assert debt.available_credit == Decimal("4200")
    assert debt.credit_utilization == Decimal("0.2")
