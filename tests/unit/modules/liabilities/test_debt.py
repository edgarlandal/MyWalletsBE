from decimal import Decimal

import pytest

from app.modules.liabilities.domain.debt import DebtKind, DebtProfile


def test_credit_balance_increases_available_credit_without_changing_utilization():
    debt = DebtProfile(
        "Tarjeta",
        DebtKind.CREDIT_CARD,
        "MXN",
        Decimal("250"),
        credit_limit=Decimal("1000"),
        credit_balance=Decimal("100"),
    )

    assert debt.available_credit == Decimal("850")
    assert debt.credit_utilization == Decimal("0.25")


def test_credit_card_requires_positive_limit():
    with pytest.raises(ValueError, match="límite mayor"):
        DebtProfile("Tarjeta", DebtKind.CREDIT_CARD, "MXN", Decimal("0"), credit_limit=Decimal("0"))
