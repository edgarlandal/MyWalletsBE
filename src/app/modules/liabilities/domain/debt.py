from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class DebtKind(StrEnum):
    CREDIT_CARD = "credit_card"
    PERSONAL_LOAN = "personal_loan"
    AUTO_LOAN = "auto_loan"
    MORTGAGE = "mortgage"
    OTHER = "other"


class RateUnit(StrEnum):
    ANNUAL = "annual"
    MONTHLY = "monthly"
    DAILY = "daily"


class RateType(StrEnum):
    NOMINAL = "nominal"
    EFFECTIVE = "effective"


@dataclass(frozen=True, slots=True)
class Rate:
    value: Decimal
    unit: RateUnit
    rate_type: RateType
    valid_from: date
    valid_until: date | None = None

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValueError("La tasa no puede ser negativa")
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValueError("La vigencia de la tasa no es válida")


def validate_monthly_payment(total_debt: Decimal, monthly_payment: Decimal) -> None:
    """V2: el pago mensual no es negativo ni supera la deuda total."""
    if monthly_payment < 0:
        raise ValueError("El pago mensual no puede ser negativo")
    if monthly_payment > total_debt:
        raise ValueError("El pago mensual no puede superar la deuda total")


@dataclass(frozen=True, slots=True)
class DebtProfile:
    name: str
    kind: DebtKind
    currency: str
    current_balance: Decimal
    credit_limit: Decimal | None = None
    original_amount: Decimal | None = None
    credit_balance: Decimal = Decimal("0")
    revolving: bool = False

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("El nombre de la deuda es obligatorio")
        if self.currency != "MXN":
            raise ValueError("El MVP solo admite MXN")
        if min(self.current_balance, self.credit_balance) < 0:
            raise ValueError("Los saldos no pueden ser negativos")
        if self.credit_limit is not None and self.credit_limit < 0:
            raise ValueError("El límite no puede ser negativo")
        if self.original_amount is not None and self.original_amount < 0:
            raise ValueError("El monto original no puede ser negativo")
        if self.kind is DebtKind.CREDIT_CARD and (
            self.credit_limit is None or self.credit_limit <= 0
        ):
            raise ValueError("Una tarjeta requiere un límite mayor que cero")
        if self.kind is not DebtKind.CREDIT_CARD and self.credit_limit is not None:
            raise ValueError("El límite de crédito solo aplica a tarjetas")

    @property
    def available_credit(self) -> Decimal | None:
        if self.credit_limit is None:
            return None
        return max(Decimal("0"), self.credit_limit - self.current_balance + self.credit_balance)

    @property
    def credit_utilization(self) -> Decimal | None:
        if self.credit_limit is None or self.credit_limit == 0:
            return None
        return self.current_balance / self.credit_limit
