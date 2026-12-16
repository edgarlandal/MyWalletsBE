from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

CENT = Decimal("0.01")


class CycleStatus(StrEnum):
    UPCOMING = "upcoming"
    OPEN_TO_PAY = "open_to_pay"
    PARTIALLY_PAID = "partially_paid"
    MINIMUM_PAID = "minimum_paid"
    PAID = "paid"
    OVERPAID = "overpaid"
    OVERDUE = "overdue"


@dataclass(frozen=True, slots=True)
class BillingCycle:
    statement_date: date
    due_date: date
    statement_balance: Decimal | None
    minimum_payment: Decimal | None
    no_interest_payment: Decimal | None
    total_paid: Decimal
    today: date

    def __post_init__(self) -> None:
        if self.due_date <= self.statement_date:
            raise ValueError("La fecha límite debe ser posterior al corte")
        for amount in (
            self.statement_balance,
            self.minimum_payment,
            self.no_interest_payment,
            self.total_paid,
        ):
            if amount is not None and amount < 0:
                raise ValueError("Los montos del ciclo no pueden ser negativos")
        if (
            self.minimum_payment is not None
            and self.no_interest_payment is not None
            and self.minimum_payment > self.no_interest_payment
        ):
            raise ValueError("El pago mínimo no puede superar el pago para no generar intereses")

    @property
    def status(self) -> CycleStatus:  # noqa: PLR0911  # tabla de decisión en orden de prioridad
        if self.today < self.statement_date:
            return CycleStatus.UPCOMING
        if (
            self.statement_balance is None
            or self.minimum_payment is None
            or self.no_interest_payment is None
        ):
            return CycleStatus.OPEN_TO_PAY
        if self.statement_balance == 0 and self.total_paid == 0:
            return CycleStatus.PAID
        if self.total_paid > self.statement_balance:
            return CycleStatus.OVERPAID
        if self.total_paid >= self.no_interest_payment:
            return CycleStatus.PAID
        if self.today > self.due_date and self.total_paid < self.minimum_payment:
            return CycleStatus.OVERDUE
        if self.total_paid >= self.minimum_payment:
            return CycleStatus.MINIMUM_PAID
        if self.total_paid > 0:
            return CycleStatus.PARTIALLY_PAID
        return CycleStatus.OPEN_TO_PAY

    @property
    def remaining_no_interest(self) -> Decimal | None:
        if self.no_interest_payment is None:
            return None
        return max(Decimal("0"), self.no_interest_payment - self.total_paid).quantize(
            CENT, rounding=ROUND_HALF_UP
        )

    @property
    def overpaid_amount(self) -> Decimal:
        if self.statement_balance is None:
            return Decimal("0.00")
        return max(Decimal("0"), self.total_paid - self.statement_balance).quantize(
            CENT, rounding=ROUND_HALF_UP
        )

    @property
    def required_payment_is_covered(self) -> bool:
        return self.minimum_payment is not None and self.total_paid >= self.minimum_payment
