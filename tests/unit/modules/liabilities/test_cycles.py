from datetime import date
from decimal import Decimal

import pytest

from app.modules.liabilities.domain.calendar import day_in_month, next_due_date
from app.modules.liabilities.domain.cycles import BillingCycle, CycleStatus


@pytest.mark.parametrize(
    ("today", "total_paid", "expected"),
    [
        (date(2026, 12, 1), Decimal("0"), CycleStatus.UPCOMING),
        (date(2026, 12, 11), Decimal("0"), CycleStatus.OPEN_TO_PAY),
        (date(2026, 12, 20), Decimal("100"), CycleStatus.PARTIALLY_PAID),
        (date(2026, 12, 31), Decimal("500"), CycleStatus.MINIMUM_PAID),
        (date(2026, 12, 31), Decimal("1000"), CycleStatus.PAID),
        (date(2026, 12, 31), Decimal("1100"), CycleStatus.OVERPAID),
        (date(2027, 1, 1), Decimal("0"), CycleStatus.OVERDUE),
    ],
)
def test_cycle_status_uses_statement_and_minimum_thresholds(today, total_paid, expected):
    cycle = BillingCycle(
        date(2026, 12, 10),
        date(2026, 12, 30),
        Decimal("1000"),
        Decimal("500"),
        Decimal("1000"),
        total_paid,
        today,
    )

    assert cycle.status is expected


def test_cycle_without_statement_data_does_not_invent_payment_amounts():
    cycle = BillingCycle(
        date(2026, 12, 10), date(2026, 12, 30), None, None, None, Decimal("0"), date(2026, 12, 12)
    )

    assert cycle.status is CycleStatus.OPEN_TO_PAY
    assert cycle.remaining_no_interest is None


def test_due_day_is_strictly_after_statement_day_even_when_same_day_number():
    assert next_due_date(date(2026, 12, 10), 10) == date(2027, 1, 10)


def test_day_31_clamps_to_last_day_of_february_in_leap_year():
    assert day_in_month(2028, 2, 31) == date(2028, 2, 29)
