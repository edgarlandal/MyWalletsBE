"""V2 (0 <= pago mensual <= deuda total) en dominio y casos de uso."""

from dataclasses import replace
from decimal import Decimal

import pytest
from tests.fakes import FakeUnitOfWork
from tests.unit.modules.liabilities.test_use_cases import (
    DEBT_ID,
    USER_ID,
    FakeRepository,
    FixedClock,
)

from app.modules.liabilities.application.use_cases.create_debt import CreateDebtUseCase
from app.modules.liabilities.application.use_cases.update_debt import UpdateDebtUseCase
from app.modules.liabilities.domain.debt import validate_monthly_payment
from app.modules.liabilities.domain.exceptions import LiabilityValidationError


@pytest.mark.parametrize(
    ("total_debt", "monthly_payment"),
    [("0", "0"), ("1000.00", "0"), ("1000.00", "1000.00"), ("1000.00", "999.99")],
)
def test_validate_monthly_payment_accepts_values_within_debt(total_debt, monthly_payment):
    validate_monthly_payment(Decimal(total_debt), Decimal(monthly_payment))


@pytest.mark.parametrize(
    ("total_debt", "monthly_payment"), [("1000.00", "1000.01"), ("0", "0.01"), ("10", "-0.01")]
)
def test_validate_monthly_payment_rejects_values_outside_debt(total_debt, monthly_payment):
    with pytest.raises(ValueError):
        validate_monthly_payment(Decimal(total_debt), Decimal(monthly_payment))


class RecordingRepository(FakeRepository):
    def __init__(self) -> None:
        super().__init__()
        self.created: dict[str, object] | None = None
        self.updated: dict[str, object] | None = None

    def create_debt(self, user_id, values, today, idempotency_key, signature):
        self.created = values
        return self.debt

    def update_debt(self, user_id, debt_id, values):
        self.updated = values
        return self.debt

    def get_current_cycle(self, user_id, debt, today):
        return None


def card_values(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "name": "NU",
        "kind": "credit_card",
        "credit_limit": Decimal("5000"),
        "current_balance": Decimal("1000"),
        "monthly_payment": Decimal("200"),
    }
    values.update(overrides)
    return values


def test_create_debt_rejects_monthly_payment_above_total_debt():
    repository = RecordingRepository()
    service = CreateDebtUseCase(repository, FixedClock(), FakeUnitOfWork())

    with pytest.raises(LiabilityValidationError, match="pago mensual"):
        service.execute(USER_ID, card_values(monthly_payment=Decimal("1000.01")), "key-12345")

    assert repository.created is None


def test_create_debt_accepts_monthly_payment_within_total_debt():
    repository = RecordingRepository()
    service = CreateDebtUseCase(repository, FixedClock(), FakeUnitOfWork())

    service.execute(USER_ID, card_values(), "key-12345")

    assert repository.created is not None


def test_update_monthly_payment_above_total_debt_is_rejected():
    repository = RecordingRepository()
    service = UpdateDebtUseCase(repository, FixedClock(), FakeUnitOfWork())

    with pytest.raises(LiabilityValidationError, match="pago mensual"):
        service.execute(USER_ID, DEBT_ID, {"monthly_payment": Decimal("1000.01")})

    assert repository.updated is None


def test_update_unrelated_field_ignores_stale_monthly_payment():
    # Arrange: un abono dejó la deuda por debajo del pago mensual.
    repository = RecordingRepository()
    repository.debt = replace(
        repository.debt, current_balance=Decimal("100"), monthly_payment=Decimal("500")
    )
    service = UpdateDebtUseCase(repository, FixedClock(), FakeUnitOfWork())

    # Act
    service.execute(USER_ID, DEBT_ID, {"name": "NU Oro"})

    # Assert
    assert repository.updated == {"name": "NU Oro"}
