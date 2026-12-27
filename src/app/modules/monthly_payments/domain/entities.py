from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Self
from uuid import UUID, uuid4

from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)
from app.modules.monthly_payments.domain.months import add_months
from app.modules.monthly_payments.domain.schedule import (
    MAX_ANNUAL_RATE,
    MAX_TERM_MONTHS,
    ChargeType,
    InterestMethod,
    PlanKind,
)

MAX_DESCRIPTION_LENGTH = 120
ZERO = Decimal("0")


class InstallmentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"


class PlanStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class Installment:
    number: int
    month: date
    amount: Decimal
    paid_amount: Decimal = ZERO
    overpaid_amount: Decimal = ZERO
    status: InstallmentStatus = InstallmentStatus.PENDING
    paid_on: date | None = None
    source_account_id: UUID | None = None
    # Lo que este pago movió de verdad en la deuda (tras pisos y topes), para revertirlo exacto.
    debt_applied: Decimal = ZERO
    monthly_applied: Decimal = ZERO
    id: UUID = field(default_factory=uuid4)

    def pay(self, amount: Decimal, paid_on: date, account_id: UUID | None) -> None:
        if self.status is InstallmentStatus.PAID:
            raise MonthlyPaymentConflictError("Este renglón ya está pagado")
        if amount <= 0:
            raise MonthlyPaymentValidationError("El monto pagado debe ser mayor que cero")
        self.status = InstallmentStatus.PAID
        self.paid_amount = amount
        self.overpaid_amount = max(ZERO, amount - self.amount)
        self.paid_on = paid_on
        self.source_account_id = account_id

    def unpay(self) -> Decimal:
        """Vuelve el renglón a pendiente y devuelve lo que se había pagado."""
        if self.status is not InstallmentStatus.PAID:
            raise MonthlyPaymentConflictError("Este renglón no está pagado")
        refunded = self.paid_amount
        self.status = InstallmentStatus.PENDING
        self.paid_amount = ZERO
        self.overpaid_amount = ZERO
        self.paid_on = None
        self.source_account_id = None
        self.debt_applied = ZERO
        self.monthly_applied = ZERO
        return refunded


@dataclass(slots=True)
class Plan:
    user_id: UUID
    debt_id: UUID
    kind: PlanKind
    description: str
    principal: Decimal
    charge: Decimal
    term_months: int
    monthly_share: Decimal
    installments: list[Installment]
    purchase_date: date | None = None
    annual_rate: Decimal | None = None
    method: InterestMethod | None = None
    charge_type: ChargeType | None = None
    charge_value: Decimal | None = None
    status: PlanStatus = PlanStatus.ACTIVE
    # Lo que el plan sumó de verdad al pago mensual al crearse (puede quedar acotado por V2).
    monthly_applied: Decimal = ZERO
    id: UUID = field(default_factory=uuid4)

    @classmethod
    def build(  # los términos opcionales dependen del tipo de plan
        cls,
        *,
        user_id: UUID,
        debt_id: UUID,
        kind: PlanKind,
        description: str,
        principal: Decimal,
        charge: Decimal,
        amounts: list[Decimal],
        first_month: date,
        purchase_date: date | None = None,
        annual_rate: Decimal | None = None,
        method: InterestMethod | None = None,
        charge_type: ChargeType | None = None,
        charge_value: Decimal | None = None,
    ) -> Self:
        description = description.strip()
        if not description or len(description) > MAX_DESCRIPTION_LENGTH:
            raise MonthlyPaymentValidationError("La descripción es obligatoria (máx. 120)")
        if not 1 <= len(amounts) <= MAX_TERM_MONTHS:
            raise MonthlyPaymentValidationError("El plazo debe ser de 1 a 120 meses")
        if any(amount <= 0 for amount in amounts):
            raise MonthlyPaymentValidationError("Cada mensualidad debe ser mayor que cero")
        if annual_rate is not None and not ZERO <= annual_rate <= MAX_ANNUAL_RATE:
            raise MonthlyPaymentValidationError("La tasa anual debe estar entre 0 y 500 %")
        installments = [
            Installment(number=index + 1, month=add_months(first_month, index), amount=amount)
            for index, amount in enumerate(amounts)
        ]
        return cls(
            user_id=user_id,
            debt_id=debt_id,
            kind=kind,
            description=description,
            principal=principal,
            charge=charge,
            term_months=len(amounts),
            monthly_share=amounts[0],
            installments=installments,
            purchase_date=purchase_date,
            annual_rate=annual_rate,
            method=method,
            charge_type=charge_type,
            charge_value=charge_value,
        )

    @property
    def total_to_pay(self) -> Decimal:
        return sum((item.amount for item in self.installments), ZERO)

    def installment(self, installment_id: UUID) -> Installment:
        match = next((item for item in self.installments if item.id == installment_id), None)
        if match is None:
            raise MonthlyPaymentNotFoundError("El renglón no existe")
        return match

    def pending_in(self, month: date) -> list[Installment]:
        return [
            item
            for item in self.installments
            if item.month == month and item.status is InstallmentStatus.PENDING
        ]

    def refresh_status(self) -> None:
        if self.status is PlanStatus.CANCELLED:
            return
        all_paid = all(item.status is InstallmentStatus.PAID for item in self.installments)
        self.status = PlanStatus.COMPLETED if all_paid else PlanStatus.ACTIVE

    @property
    def monthly_contribution(self) -> Decimal:
        """Lo que este plan suma al pago mensual de la deuda (los manuales no suman)."""
        return ZERO if self.kind is PlanKind.MANUAL else self.monthly_share

    @property
    def debt_contribution(self) -> Decimal:
        """Lo que este plan sumó a la deuda total al crearse."""
        if self.kind is PlanKind.PURCHASE:
            return self.total_to_pay
        if self.kind is PlanKind.DEFERRAL:
            return self.charge
        return ZERO

    def ensure_open(self) -> None:
        if self.status is PlanStatus.CANCELLED:
            raise MonthlyPaymentConflictError("El plan está cancelado")

    def cancel(self) -> None:
        self.ensure_open()
        if any(item.status is InstallmentStatus.PAID for item in self.installments):
            raise MonthlyPaymentConflictError("Desmarca los pagos antes de cancelar el plan")
        self.status = PlanStatus.CANCELLED

    def edit_installment(self, installment_id: UUID, amount: Decimal, month: date) -> None:
        target = self.installment(installment_id)
        if self.kind is not PlanKind.MANUAL or target.status is not InstallmentStatus.PENDING:
            raise MonthlyPaymentConflictError("Solo se editan renglones manuales pendientes")
        if amount <= 0:
            raise MonthlyPaymentValidationError("La mensualidad debe ser mayor que cero")
        target.amount = amount
        target.month = month


def next_monthly_payment(current: Decimal, delta: Decimal, total_debt: Decimal) -> Decimal:
    """Nuevo pago mensual de la deuda, acotado a [0, deuda total] (regla V2 de Deudas)."""
    return max(ZERO, min(current + delta, total_debt))
