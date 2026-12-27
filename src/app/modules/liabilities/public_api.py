"""Interfaz pública del módulo de Deudas para otros módulos.

Es la única vía permitida para leer o ajustar una cuenta de deuda desde fuera
(p. ej. el adaptador ``DebtAccountGateway`` de Pagos Mensuales). Ninguna función
hace commit: corren dentro de la transacción (Unit of Work) del llamador, que
decide el commit o el rollback.

Vocabulario expuesto -> columna interna:
``credit_total`` -> ``credit_limit`` · ``total_debt`` -> ``current_balance``.
"""

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.liabilities.domain.debt import validate_monthly_payment
from app.modules.liabilities.infrastructure.models import DebtAuditRecord, DebtRecord


@dataclass(frozen=True, slots=True)
class AccountSnapshot:
    id: UUID
    name: str
    currency: str
    credit_total: Decimal | None  # None en préstamos: V1 no aplica.
    total_debt: Decimal
    monthly_payment: Decimal
    version: int


class AccountNotFoundError(Exception):
    """La cuenta no existe, es de otro usuario o no está activa."""


class CreditLimitExceededError(Exception):
    """V1: la deuda total superaría el crédito total."""

    def __init__(self, available_credit: Decimal) -> None:
        super().__init__(f"Crédito disponible: {available_credit}")
        self.available_credit = available_credit


class MonthlyPaymentExceedsDebtError(Exception):
    """V2: el pago mensual sería negativo o mayor que la deuda total."""


def get_for_update(session: Session, user_id: UUID, debt_id: UUID) -> AccountSnapshot:
    """Bloquea la fila de la cuenta (SELECT ... FOR UPDATE) y devuelve su estado."""
    return _snapshot(_locked(session, user_id, debt_id))


def set_total_debt(
    session: Session, user_id: UUID, debt_id: UUID, total_debt: Decimal
) -> AccountSnapshot:
    """Fija la deuda total validando V1 (si hay crédito total) y que no sea negativa.

    Lanza ``ValueError`` si es negativa.

    No valida V2: un pago puede dejar la deuda por debajo del pago mensual y el
    llamador ajusta después el pago mensual con ``set_monthly_payment``.
    """
    record = _locked(session, user_id, debt_id)
    if total_debt < 0:
        raise ValueError("La deuda total no puede ser negativa")
    # Solo se valida al subir: una cuenta ya sobregirada debe poder recibir pagos.
    increases = total_debt > record.current_balance
    if increases and record.credit_limit is not None and total_debt > record.credit_limit:
        available = max(Decimal("0"), record.credit_limit - record.current_balance)
        raise CreditLimitExceededError(available)
    _apply(session, record, "current_balance", total_debt)
    if total_debt == 0 and record.status == "active":
        record.status = "settled"
    elif total_debt > 0 and record.status == "settled":
        record.status = "active"
    return _snapshot(record)


def set_monthly_payment(
    session: Session, user_id: UUID, debt_id: UUID, monthly_payment: Decimal
) -> AccountSnapshot:
    """Fija el pago mensual validando V2 contra la deuda total ya ajustada."""
    record = _locked(session, user_id, debt_id)
    try:
        validate_monthly_payment(record.current_balance, monthly_payment)
    except ValueError as exc:
        raise MonthlyPaymentExceedsDebtError(str(exc)) from exc
    _apply(session, record, "monthly_payment", monthly_payment)
    return _snapshot(record)


def list_debt_names(session: Session, user_id: UUID) -> dict[UUID, str]:
    """Nombres de las deudas no archivadas del usuario, para mostrarlas en otros módulos."""
    rows = session.execute(
        select(DebtRecord.id, DebtRecord.name).where(
            DebtRecord.user_id == user_id, DebtRecord.status != "archived"
        )
    )
    return {row.id: row.name for row in rows}


def _locked(session: Session, user_id: UUID, debt_id: UUID) -> DebtRecord:
    # Liquidada (settled) sigue siendo utilizable: una compra nueva la reactiva.
    record = session.scalar(
        select(DebtRecord)
        .where(
            DebtRecord.user_id == user_id,
            DebtRecord.id == debt_id,
            DebtRecord.status != "archived",
        )
        .with_for_update()
    )
    if record is None:
        raise AccountNotFoundError
    return record


def _apply(session: Session, record: DebtRecord, field: str, value: Decimal) -> None:
    before = getattr(record, field)
    if before == value:
        return
    setattr(record, field, value)
    record.version += 1
    session.add(
        DebtAuditRecord(
            user_id=record.user_id,
            debt_id=record.id,
            entity_type="debt",
            entity_id=record.id,
            action="external_adjustment",
            details={field: f"{before} -> {value}"},
        )
    )
    session.flush()


def _snapshot(record: DebtRecord) -> AccountSnapshot:
    return AccountSnapshot(
        id=record.id,
        name=record.name,
        currency=record.currency,
        credit_total=record.credit_limit,
        total_debt=record.current_balance,
        monthly_payment=record.monthly_payment,
        version=record.version,
    )
