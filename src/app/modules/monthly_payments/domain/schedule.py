"""Cómo se reparte un monto en renglones mensuales."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import StrEnum

from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.shared.domain.amortization import MONEY_QUANTUM, calculate_amortization, monthly_rate

MAX_TERM_MONTHS = 120
MAX_ANNUAL_RATE = Decimal("500")
PERCENT = Decimal("100")
# calculate_amortization exige una fecha; aquí solo interesan los montos.
_ANY_DUE_DATE = date(2000, 1, 1)


class PlanKind(StrEnum):
    MANUAL = "manual"
    PURCHASE = "purchase"
    DEFERRAL = "deferral"


class InterestMethod(StrEnum):
    FRENCH = "french"
    FLAT = "flat"


class ChargeType(StrEnum):
    AMOUNT = "amount"
    PERCENT = "percent"


def money(value: Decimal) -> Decimal:
    try:
        return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise MonthlyPaymentValidationError("El monto es demasiado grande") from exc


def split_evenly(total: Decimal, term: int) -> list[Decimal]:
    """Cuotas iguales; el residuo de centavos va al último renglón para que sumen exacto."""
    share = money(total / Decimal(term))
    return [share] * (term - 1) + [money(total) - share * (term - 1)]


def purchase_amounts(
    principal: Decimal, term: int, annual_rate: Decimal, method: InterestMethod | None
) -> list[Decimal]:
    if annual_rate == 0:
        return split_evenly(principal, term)
    if method is None:
        raise MonthlyPaymentValidationError("Indica el método de intereses (french o flat)")
    rate = monthly_rate(annual_rate / PERCENT, "annual", "nominal")
    if method is InterestMethod.FLAT:
        return split_evenly(principal + principal * rate * term, term)
    schedule, _ = calculate_amortization(principal, rate, term, _ANY_DUE_DATE, "fixed_payment")
    amounts = [row.payment for row in schedule]
    # La cuota redondeada puede dejar capital sin cubrir: el último renglón lo liquida.
    amounts[-1] += schedule[-1].remaining_balance
    return amounts


def deferral_charge(principal: Decimal, charge_type: ChargeType, value: Decimal) -> Decimal:
    if value < 0:
        raise MonthlyPaymentValidationError("El cargo no puede ser negativo")
    if charge_type is ChargeType.AMOUNT:
        return money(value)
    return money(principal * value / PERCENT)
