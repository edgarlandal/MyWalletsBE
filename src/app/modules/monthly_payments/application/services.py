"""Orquestación compartida por los casos de uso del módulo."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.monthly_payments.application.dtos import SettleInput
from app.modules.monthly_payments.application.ports import Clock, DebtGateway
from app.modules.monthly_payments.domain.entities import (
    Installment,
    Plan,
    PlanStatus,
    next_monthly_payment,
)
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.modules.monthly_payments.domain.schedule import MAX_TERM_MONTHS

ZERO = Decimal("0")


def require_plan(
    repository: MonthlyPaymentRepository,
    user_id: UUID,
    *,
    plan_id: UUID | None = None,
    installment_id: UUID | None = None,
) -> Plan:
    if plan_id is not None:
        plan = repository.get(user_id, plan_id)
    elif installment_id is not None:
        plan = repository.get_by_installment(user_id, installment_id)
    else:
        plan = None
    if plan is None:
        raise MonthlyPaymentNotFoundError("El plan o renglón no existe")
    return plan


def adjust_debt(
    debts: DebtGateway,
    user_id: UUID,
    debt_id: UUID,
    *,
    total_delta: Decimal,
    monthly_delta: Decimal,
) -> tuple[Decimal, Decimal]:
    """Mueve la deuda total (mínimo 0) y luego el pago mensual, acotado a la deuda nueva.

    Devuelve los cambios aplicados de verdad (total, mensual), que pueden diferir de los
    pedidos por el piso en 0 y el tope V2; revertir exige usar estos, no los pedidos.
    """
    debt = debts.get_for_update(user_id, debt_id)
    total = max(ZERO, debt.total_debt + total_delta)
    if total != debt.total_debt:
        debts.set_total_debt(user_id, debt_id, total)
    monthly = next_monthly_payment(debt.monthly_payment, monthly_delta, total)
    if monthly != debt.monthly_payment:
        debts.set_monthly_payment(user_id, debt_id, monthly)
    return total - debt.total_debt, monthly - debt.monthly_payment


def lock_plan(
    repository: MonthlyPaymentRepository,
    debts: DebtGateway,
    user_id: UUID,
    *,
    plan_id: UUID | None = None,
    installment_id: UUID | None = None,
) -> Plan:
    """Bloquea la deuda del plan y después lo lee, para serializar cambios simultáneos.

    Leer el plan antes del bloqueo deja que dos solicitudes a la vez vean el renglón
    pendiente y lo paguen dos veces.
    """
    debt_id = repository.find_debt_id(user_id, plan_id=plan_id, installment_id=installment_id)
    if debt_id is None:
        raise MonthlyPaymentNotFoundError("El plan o renglón no existe")
    debts.get_for_update(user_id, debt_id)
    return require_plan(repository, user_id, plan_id=plan_id, installment_id=installment_id)


def settle_installment(
    debts: DebtGateway, plan: Plan, installment: Installment, data: SettleInput
) -> None:
    """Marca un renglón pagado y baja la deuda; libera la cuota si el plan se completa."""
    installment.pay(data.amount, data.paid_on, data.account_id)
    plan.refresh_status()
    released = plan.monthly_applied if plan.status is PlanStatus.COMPLETED else ZERO
    debt_applied, monthly_applied = adjust_debt(
        debts, plan.user_id, plan.debt_id, total_delta=-data.amount, monthly_delta=-released
    )
    installment.debt_applied = debt_applied
    installment.monthly_applied = monthly_applied


def validate_term(term_months: int) -> None:
    if not 1 <= term_months <= MAX_TERM_MONTHS:
        raise MonthlyPaymentValidationError("El plazo debe ser de 1 a 120 meses")


def ensure_not_future(paid_on: date, clock: Clock) -> None:
    if paid_on > clock.today():
        raise MonthlyPaymentValidationError("La fecha de pago no puede ser futura")
