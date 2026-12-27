from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.monthly_payments.application.dtos import CalendarDebtOutput, CalendarMonthOutput
from app.modules.monthly_payments.application.ports import DebtGateway
from app.modules.monthly_payments.domain.entities import InstallmentStatus
from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.modules.monthly_payments.domain.months import add_months, month_start
from app.modules.monthly_payments.domain.repositories import (
    CalendarEntry,
    MonthlyPaymentRepository,
)

MAX_CALENDAR_MONTHS = 24
ZERO = Decimal("0")


class GetCalendarUseCase:
    """Vista mes a mes: cuánto toca pagar, por deuda, y cuánto ya se pagó."""

    def __init__(self, repository: MonthlyPaymentRepository, debts: DebtGateway) -> None:
        self._repository = repository
        self._debts = debts

    def execute(
        self, user_id: UUID, start: date, end: date, debt_id: UUID | None
    ) -> list[CalendarMonthOutput]:
        months = _month_range(month_start(start), month_start(end))
        entries = self._repository.calendar(user_id, months[0], months[-1], debt_id)
        names = self._debts.names(user_id)
        by_month: dict[date, list[CalendarEntry]] = defaultdict(list)
        for entry in entries:
            by_month[entry.installment.month].append(entry)
        return [_month_output(month, by_month[month], names) for month in months]


def _month_range(start: date, end: date) -> list[date]:
    if end < start:
        raise MonthlyPaymentValidationError("El mes final no puede ser antes del inicial")
    months = [start]
    while months[-1] < end:
        months.append(add_months(months[-1], 1))
    if len(months) > MAX_CALENDAR_MONTHS:
        raise MonthlyPaymentValidationError("El rango máximo es de 24 meses")
    return months


def _paid(entries: list[CalendarEntry]) -> Decimal:
    # Topado al monto del renglón: un sobrepago no infla el mes y un pago parcial no lo cubre.
    return sum(
        (
            min(e.installment.paid_amount, e.installment.amount)
            for e in entries
            if e.installment.status is InstallmentStatus.PAID
        ),
        ZERO,
    )


def _month_output(
    month: date, entries: list[CalendarEntry], names: dict[UUID, str]
) -> CalendarMonthOutput:
    by_debt: dict[UUID, list[CalendarEntry]] = defaultdict(list)
    for entry in entries:
        by_debt[entry.debt_id].append(entry)
    debts = tuple(
        CalendarDebtOutput(
            debt_id=debt_id,
            debt_name=names.get(debt_id, ""),
            total=sum((e.installment.amount for e in items), ZERO),
            paid=_paid(items),
            entries=tuple(items),
        )
        for debt_id, items in by_debt.items()
    )
    total = sum((d.total for d in debts), ZERO)
    paid = sum((d.paid for d in debts), ZERO)
    return CalendarMonthOutput(month, total, paid, total - paid, debts)
