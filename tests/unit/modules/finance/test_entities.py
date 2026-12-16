from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.finance.domain.entities import Account, Transaction, TransactionKind
from app.modules.finance.domain.exceptions import (
    AccountArchivedError,
    InsufficientFundsError,
    InvalidYieldPeriodError,
)


def make_account(**overrides: object) -> Account:
    values: dict[str, object] = {"user_id": uuid4(), "name": "Nómina", "balance": Decimal("1000")}
    values.update(overrides)
    return Account(**values)  # type: ignore[arg-type]  # overrides de prueba


def movement(account: Account, kind: TransactionKind, amount: str) -> Transaction:
    return Transaction(
        user_id=account.user_id,
        account_id=account.id,
        kind=kind,
        amount=Decimal(amount),
        description="x",
        effective_date=date(2026, 1, 1),
    )


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (TransactionKind.INCOME, "1100"),
        (TransactionKind.INTEREST, "1100"),
        (TransactionKind.EXPENSE, "900"),
        (TransactionKind.FEE, "900"),
        (TransactionKind.ADJUSTMENT, "100"),
    ],
)
def test_apply_by_kind_updates_balance(kind: TransactionKind, expected: str) -> None:
    account = make_account()

    account.apply(movement(account, kind, "100"))

    assert account.balance == Decimal(expected)


def test_apply_expense_over_balance_raises() -> None:
    account = make_account()

    with pytest.raises(InsufficientFundsError):
        account.apply(movement(account, TransactionKind.EXPENSE, "1000.01"))
    assert account.balance == Decimal("1000")


def test_ensure_active_archived_raises() -> None:
    with pytest.raises(AccountArchivedError):
        make_account(is_archived=True).ensure_active("archivada")


def test_estimate_yield_nominal_and_effective() -> None:
    nominal = make_account(balance=Decimal("10000"), annual_rate=Decimal("0.10"))
    effective = make_account(
        balance=Decimal("10000"), annual_rate=Decimal("0.10"), rate_type="effective"
    )

    assert nominal.estimate_yield(365) == Decimal("1000.00")
    assert effective.estimate_yield(365) == Decimal("1000.00")
    assert effective.estimate_yield(30) < nominal.estimate_yield(30)


@pytest.mark.parametrize("days", [0, 367])
def test_estimate_yield_out_of_range_raises(days: int) -> None:
    with pytest.raises(InvalidYieldPeriodError):
        make_account().estimate_yield(days)
