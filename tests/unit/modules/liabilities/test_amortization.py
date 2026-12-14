from datetime import date
from decimal import Decimal

from app.modules.liabilities.domain.amortization import calculate_amortization


def test_fixed_payment_amortization_rounds_to_cents_and_ends_at_zero():
    schedule, missing = calculate_amortization(
        Decimal("1200"),
        Decimal("0.01"),
        12,
        date(2027, 1, 31),
        "fixed_payment",
    )

    assert missing == []
    assert len(schedule) == 12
    assert schedule[0].due_date == date(2027, 1, 31)
    assert schedule[1].due_date == date(2027, 2, 28)
    assert schedule[-1].remaining_balance == Decimal("0")


def test_amortization_reports_missing_inputs():
    schedule, missing = calculate_amortization(None, None, None, None)

    assert schedule == []
    assert missing == ["original_amount", "monthly_rate", "term_months", "next_due_date"]
