from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.modules.liabilities.domain.calendar import current_statement_date, next_due_date
from app.modules.liabilities.domain.cycles import BillingCycle, CycleStatus
from app.modules.liabilities.domain.entities import CycleData, DebtData
from app.modules.liabilities.domain.exceptions import LiabilityConflictError
from app.modules.liabilities.infrastructure.models import (
    BillingCycleRecord,
    DebtAuditRecord,
    DebtPaymentRecord,
    DebtRecord,
)

# Lo pagado del ciclo como subconsulta: ciclo y total llegan en una sola consulta.
TOTAL_PAID = (
    select(func.coalesce(func.sum(DebtPaymentRecord.amount), 0))
    .where(
        DebtPaymentRecord.user_id == BillingCycleRecord.user_id,
        DebtPaymentRecord.cycle_id == BillingCycleRecord.id,
        DebtPaymentRecord.status == "active",
    )
    .correlate(BillingCycleRecord)
    .scalar_subquery()
)

_PaidCycle = aliased(BillingCycleRecord)
# Abonado en el ciclo o en los siguientes: ponerse al corriente después también cubre el mínimo.
PAID_SINCE = (
    select(func.coalesce(func.sum(DebtPaymentRecord.amount), 0))
    .join(_PaidCycle, _PaidCycle.id == DebtPaymentRecord.cycle_id)
    .where(
        DebtPaymentRecord.debt_id == BillingCycleRecord.debt_id,
        DebtPaymentRecord.status == "active",
        _PaidCycle.statement_date >= BillingCycleRecord.statement_date,
    )
    .correlate(BillingCycleRecord)
    .scalar_subquery()
)


class SqlAlchemyCycleRepository:
    """Ciclos de corte y pago; base de los demás repositorios de deudas."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_current_cycle(self, user_id: UUID, debt: DebtData, today: date) -> CycleData | None:
        if debt.statement_day is None or debt.due_day is None:
            return None
        row = self._session.execute(
            select(BillingCycleRecord, TOTAL_PAID).where(
                BillingCycleRecord.user_id == user_id,
                BillingCycleRecord.debt_id == debt.id,
                BillingCycleRecord.statement_date
                == current_statement_date(today, debt.statement_day),
            )
        ).one_or_none()
        if row:
            return self._to_cycle_data(row[0], row[1], today)
        # Solo se bloquea la deuda para crear el ciclo que falta.
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt.id)
            .with_for_update()
        )
        if record is None:
            return None
        return self._cycle_data(self._ensure_cycle(record, today), today)

    def list_cycles(self, user_id: UUID, debt_id: UUID, today: date) -> list[CycleData]:
        rows = self._session.execute(
            select(BillingCycleRecord, TOTAL_PAID)
            .where(BillingCycleRecord.user_id == user_id, BillingCycleRecord.debt_id == debt_id)
            .order_by(BillingCycleRecord.statement_date.desc())
        )
        return [self._to_cycle_data(record, paid, today) for record, paid in rows]

    def list_overdue_cycles(
        self, user_id: UUID, today_by_debt: Mapping[UUID, date]
    ) -> list[CycleData]:
        if not today_by_debt:
            return []
        rows = self._session.execute(
            select(BillingCycleRecord, TOTAL_PAID)
            .where(
                BillingCycleRecord.user_id == user_id,
                BillingCycleRecord.debt_id.in_(today_by_debt),
                BillingCycleRecord.due_date < max(today_by_debt.values()),
                BillingCycleRecord.minimum_payment > PAID_SINCE,
            )
            .order_by(BillingCycleRecord.statement_date)
        )
        cycles = [
            self._to_cycle_data(record, paid, today_by_debt[record.debt_id])
            for record, paid in rows
        ]
        return [cycle for cycle in cycles if cycle.status == CycleStatus.OVERDUE.value]

    def set_statement(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        balance: Decimal,
        minimum: Decimal,
        no_interest: Decimal,
        today: date,
    ) -> CycleData | None:
        cycle = self._session.scalar(
            select(BillingCycleRecord)
            .where(
                BillingCycleRecord.user_id == user_id,
                BillingCycleRecord.debt_id == debt_id,
                BillingCycleRecord.id == cycle_id,
            )
            .with_for_update()
        )
        if cycle is None:
            return None
        cycle.statement_balance = balance
        cycle.minimum_payment = minimum
        cycle.no_interest_payment = no_interest
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=debt_id,
                entity_type="cycle",
                entity_id=cycle_id,
                action="statement_captured",
                details={
                    "statement_balance": str(balance),
                    "minimum_payment": str(minimum),
                    "no_interest_payment": str(no_interest),
                },
            )
        )
        self._session.flush()
        return self._cycle_data(cycle, today)

    def _ensure_cycle(self, debt: DebtRecord, today: date) -> BillingCycleRecord:
        if debt.statement_day is None or debt.due_day is None:
            raise LiabilityConflictError("La deuda no tiene días de corte y pago configurados")
        statement_date = current_statement_date(today, debt.statement_day)
        cycle = self._session.scalar(
            select(BillingCycleRecord).where(
                BillingCycleRecord.user_id == debt.user_id,
                BillingCycleRecord.debt_id == debt.id,
                BillingCycleRecord.statement_date == statement_date,
            )
        )
        if cycle:
            return cycle
        cycle = BillingCycleRecord(
            user_id=debt.user_id,
            debt_id=debt.id,
            statement_date=statement_date,
            due_date=next_due_date(statement_date, debt.due_day),
        )
        self._session.add(cycle)
        self._session.flush()
        return cycle

    def _cycle_for_date(self, debt: DebtData, statement_date: date) -> BillingCycleRecord:
        if debt.due_day is None:
            raise LiabilityConflictError("La deuda no tiene un día de pago configurado")
        record = self._session.scalar(
            select(BillingCycleRecord).where(
                BillingCycleRecord.user_id == debt.user_id,
                BillingCycleRecord.debt_id == debt.id,
                BillingCycleRecord.statement_date == statement_date,
            )
        )
        if record:
            return record
        record = BillingCycleRecord(
            user_id=debt.user_id,
            debt_id=debt.id,
            statement_date=statement_date,
            due_date=next_due_date(statement_date, debt.due_day),
        )
        self._session.add(record)
        self._session.flush()
        return record

    def _cycle_data(self, record: BillingCycleRecord, today: date) -> CycleData:
        total_paid = self._session.scalar(
            select(TOTAL_PAID)
            .select_from(BillingCycleRecord)
            .where(BillingCycleRecord.id == record.id)
        )
        return self._to_cycle_data(record, total_paid or Decimal("0"), today)

    @staticmethod
    def _to_cycle_data(record: BillingCycleRecord, total_paid: Decimal, today: date) -> CycleData:
        business_cycle = BillingCycle(
            record.statement_date,
            record.due_date,
            record.statement_balance,
            record.minimum_payment,
            record.no_interest_payment,
            total_paid,
            today,
        )
        return CycleData(
            record.id,
            record.debt_id,
            record.statement_date,
            record.due_date,
            record.statement_balance,
            record.minimum_payment,
            record.no_interest_payment,
            total_paid,
            business_cycle.remaining_no_interest,
            business_cycle.overpaid_amount,
            business_cycle.status.value,
        )
