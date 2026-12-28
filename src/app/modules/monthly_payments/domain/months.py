"""Un mes se representa como ``date`` con día 1."""

from datetime import MAXYEAR, date

from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError

MONTHS_PER_YEAR = 12


def month_start(day: date) -> date:
    return day.replace(day=1)


def add_months(month: date, count: int) -> date:
    absolute = month.year * MONTHS_PER_YEAR + month.month - 1 + count
    if absolute // MONTHS_PER_YEAR > MAXYEAR:
        raise MonthlyPaymentValidationError("El plan termina en una fecha demasiado lejana")
    return date(absolute // MONTHS_PER_YEAR, absolute % MONTHS_PER_YEAR + 1, 1)
