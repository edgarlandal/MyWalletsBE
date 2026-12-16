import calendar
from datetime import date

FIRST_DAY, LAST_DAY = 1, 31
MONTHS_PER_YEAR = 12


def day_in_month(year: int, month: int, requested_day: int) -> date:
    if not FIRST_DAY <= requested_day <= LAST_DAY:
        raise ValueError("El día debe estar entre 1 y 31")
    return date(year, month, min(requested_day, calendar.monthrange(year, month)[1]))


def next_occurrence_after(reference: date, day: int) -> date:
    candidate = day_in_month(reference.year, reference.month, day)
    if candidate > reference:
        return candidate
    year, month = reference.year, reference.month + 1
    if month > MONTHS_PER_YEAR:
        year, month = year + 1, 1
    return day_in_month(year, month, day)


def current_statement_date(today: date, statement_day: int) -> date:
    candidate = day_in_month(today.year, today.month, statement_day)
    if candidate <= today:
        return candidate
    year, month = today.year, today.month - 1
    if month == 0:
        year, month = year - 1, 12
    return day_in_month(year, month, statement_day)


def next_statement_date(today: date, statement_day: int) -> date:
    candidate = day_in_month(today.year, today.month, statement_day)
    if candidate >= today:
        return candidate
    year, month = today.year, today.month + 1
    if month > MONTHS_PER_YEAR:
        year, month = year + 1, 1
    return day_in_month(year, month, statement_day)


def next_due_date(statement_date: date, due_day: int) -> date:
    return next_occurrence_after(statement_date, due_day)
