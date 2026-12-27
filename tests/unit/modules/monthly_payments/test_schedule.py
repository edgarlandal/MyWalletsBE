from datetime import date
from decimal import Decimal

import pytest

from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.modules.monthly_payments.domain.months import add_months, month_start
from app.modules.monthly_payments.domain.schedule import (
    ChargeType,
    InterestMethod,
    deferral_charge,
    purchase_amounts,
    split_evenly,
)
from app.shared.domain.amortization import calculate_amortization


def test_split_evenly_puts_cents_residue_on_last_installment():
    assert split_evenly(Decimal("1000"), 3) == [
        Decimal("333.33"),
        Decimal("333.33"),
        Decimal("333.34"),
    ]


def test_purchase_amounts_without_rate_splits_evenly():
    assert purchase_amounts(Decimal("1200"), 3, Decimal("0"), None) == [Decimal("400.00")] * 3


def test_purchase_amounts_flat_adds_simple_interest():
    amounts = purchase_amounts(Decimal("1200"), 12, Decimal("12"), InterestMethod.FLAT)

    assert sum(amounts) == Decimal("1344.00")
    assert amounts[0] == Decimal("112.00")


def test_purchase_amounts_french_matches_fixed_payment():
    amounts = purchase_amounts(Decimal("10000"), 12, Decimal("24"), InterestMethod.FRENCH)

    assert amounts[0] == Decimal("945.60")
    assert len(amounts) == 12


def test_purchase_amounts_with_rate_and_no_method_raises():
    with pytest.raises(MonthlyPaymentValidationError):
        purchase_amounts(Decimal("1000"), 3, Decimal("10"), None)


def test_deferral_charge_percent():
    assert deferral_charge(Decimal("5000"), ChargeType.PERCENT, Decimal("3.5")) == Decimal("175.00")


def test_deferral_charge_amount():
    assert deferral_charge(Decimal("5000"), ChargeType.AMOUNT, Decimal("250")) == Decimal("250.00")


def test_add_months_rolls_year():
    assert add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)


def test_month_start_returns_first_day():
    assert month_start(date(2026, 12, 19)) == date(2026, 12, 1)


@pytest.mark.parametrize(
    ("principal", "term", "rate"),
    [("1000", 6, "1"), ("12345.67", 24, "60"), ("250000", 120, "499")],
)
def test_purchase_amounts_french_repays_all_principal(principal, term, rate):
    principal, rate = Decimal(principal), Decimal(rate)
    amounts = purchase_amounts(principal, term, rate, InterestMethod.FRENCH)
    schedule, _ = calculate_amortization(
        principal, rate / 100 / 12, term, date(2000, 1, 1), "fixed_payment"
    )

    interest = sum(row.interest for row in schedule)
    assert sum(amounts) - interest == principal
