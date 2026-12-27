import calendar
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MONEY_QUANTUM = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Installment:
    number: int
    due_date: date | None
    payment: Decimal
    principal: Decimal
    interest: Decimal
    remaining_balance: Decimal


def calculate_amortization(
    principal: Decimal | None,
    monthly_rate: Decimal | None,
    term_months: int | None,
    first_due_date: date | None,
    method: str = "fixed_payment",
) -> tuple[list[Installment], list[str]]:
    missing = [
        name
        for name, value in (
            ("original_amount", principal),
            ("monthly_rate", monthly_rate),
            ("term_months", term_months),
            ("next_due_date", first_due_date),
        )
        if value is None
    ]
    if missing:
        return [], missing
    if principal is None or monthly_rate is None or term_months is None or first_due_date is None:
        return [], missing
    if method not in {"fixed_payment", "straight_line"}:
        return [], ["amortization_method"]
    if method == "straight_line":
        principal_payment = (principal / Decimal(term_months)).quantize(
            MONEY_QUANTUM, rounding=ROUND_HALF_UP
        )
        payment = principal_payment
    elif monthly_rate == 0:
        payment = principal / Decimal(term_months)
    else:
        factor = (Decimal("1") + monthly_rate) ** term_months
        payment = principal * monthly_rate * factor / (factor - Decimal("1"))
    payment = payment.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    balance = principal
    schedule: list[Installment] = []
    for index in range(1, term_months + 1):
        interest = (balance * monthly_rate).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        principal_part = min(
            balance, principal_payment if method == "straight_line" else payment - interest
        )
        balance = max(Decimal("0"), balance - principal_part)
        absolute_month = first_due_date.month - 1 + index - 1
        year = first_due_date.year + absolute_month // 12
        month = absolute_month % 12 + 1
        due_date = date(year, month, min(first_due_date.day, calendar.monthrange(year, month)[1]))
        schedule.append(
            Installment(
                index, due_date, principal_part + interest, principal_part, interest, balance
            )
        )
    return schedule, []


MONTHS_PER_YEAR = Decimal("12")


def monthly_rate(rate: Decimal, unit: str, rate_type: str) -> Decimal:
    """Convierte una tasa anual (nominal o efectiva) o mensual a tasa mensual."""
    if unit != "annual":
        return rate
    if rate_type == "effective":
        return (Decimal("1") + rate) ** (Decimal("1") / MONTHS_PER_YEAR) - Decimal("1")
    return rate / MONTHS_PER_YEAR
