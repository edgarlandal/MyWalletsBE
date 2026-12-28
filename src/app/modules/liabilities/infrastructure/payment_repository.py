from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select

from app.modules.finance.public_api import record_liability_payment, reverse_liability_payment
from app.modules.liabilities.domain.entities import CycleData, DebtData, PaymentData
from app.modules.liabilities.domain.exceptions import LiabilityConflictError, LiabilityNotFoundError
from app.modules.liabilities.infrastructure.mappers import payment_to_data
from app.modules.liabilities.infrastructure.models import (
    BillingCycleRecord,
    DebtAuditRecord,
    DebtPaymentRecord,
    DebtRecord,
)
from app.modules.liabilities.infrastructure.notification_repository import (
    SqlAlchemyNotificationRepository,
)


class SqlAlchemyPaymentRepository(SqlAlchemyNotificationRepository):
    """Abonos y saldo a favor; registrar un abono también genera su aviso."""

    def register_payment(
        self,
        user_id: UUID,
        debt: DebtData,
        cycle: CycleData,
        values: dict[str, object],
        idempotency_key: str,
    ) -> PaymentData:
        existing = self._session.scalar(
            select(DebtPaymentRecord).where(
                DebtPaymentRecord.user_id == user_id,
                DebtPaymentRecord.debt_id == debt.id,
                DebtPaymentRecord.idempotency_key == idempotency_key,
            )
        )
        if existing:
            if (
                existing.amount != Decimal(str(values["amount"]))
                or existing.cycle_id != cycle.id
                or existing.paid_on != values["paid_on"]
                or existing.source_account_id != values.get("source_account_id")
                or existing.kind != values.get("kind", "regular")
            ):
                raise LiabilityConflictError("La clave de idempotencia ya se usó con otros datos")
            return self._payment_data(existing)
        debt_record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt.id)
            .with_for_update()
        )
        if debt_record is None:
            raise LiabilityNotFoundError
        self._ensure_not_archived(debt_record)
        amount = Decimal(str(values["amount"]))
        overpayment = max(Decimal("0"), amount - debt_record.current_balance)
        paid_on = values["paid_on"]
        if not isinstance(paid_on, date):
            raise LiabilityConflictError("La fecha del pago no es válida")
        source_account_id = values.get("source_account_id")
        kind = str(values.get("kind", "regular"))
        if source_account_id is not None:
            source_account_id = UUID(str(source_account_id))
            record_liability_payment(
                self._session, user_id, UUID(str(source_account_id)), amount, paid_on, debt.name
            )
        payment = DebtPaymentRecord(
            user_id=user_id,
            debt_id=debt.id,
            cycle_id=cycle.id,
            idempotency_key=idempotency_key,
            amount=amount,
            paid_on=paid_on,
            source_account_id=source_account_id,
            kind=kind,
            overpayment_amount=overpayment,
            note=values.get("note"),
        )
        debt_record.current_balance -= amount - overpayment
        # El pago va antes del recálculo: el saldo a favor se suma desde los pagos guardados.
        self._session.add(payment)
        self._session.flush()
        self._recalculate_credit_balance(debt_record)
        if debt_record.current_balance == 0 and debt_record.status == "active":
            debt_record.status = "settled"
        debt_record.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=debt.id,
                entity_type="payment",
                entity_id=payment.id,
                action="registered",
                details={"amount": str(amount), "overpayment_amount": str(overpayment)},
            )
        )
        cycle_record = self._session.get(BillingCycleRecord, cycle.id)
        if cycle_record is not None:
            self._add_notification(
                user_id,
                debt,
                cycle_record,
                "payment_received",
                0,
                "Pago registrado",
                f"Se registró un pago de {amount:.2f} MXN para {debt.name}.",
                payment.paid_on,
            )
            if overpayment > 0:
                self._add_notification(
                    user_id,
                    debt,
                    cycle_record,
                    "overpayment_detected",
                    0,
                    "Saldo a favor generado",
                    f"El pago de {debt.name} generó {overpayment:.2f} MXN a favor.",
                    payment.paid_on,
                )
        self._session.flush()
        self._session.refresh(payment)
        return self._payment_data(payment)

    def list_payments(
        self, user_id: UUID, debt_id: UUID, cycle_id: UUID | None
    ) -> list[PaymentData]:
        query = select(DebtPaymentRecord).where(
            DebtPaymentRecord.user_id == user_id, DebtPaymentRecord.debt_id == debt_id
        )
        if cycle_id:
            query = query.where(DebtPaymentRecord.cycle_id == cycle_id)
        return [
            self._payment_data(item)
            for item in self._session.scalars(query.order_by(DebtPaymentRecord.paid_on.desc()))
        ]

    def void_payment(self, user_id: UUID, debt_id: UUID, payment_id: UUID, reason: str) -> bool:
        payment, debt = self._locked_payment(user_id, debt_id, payment_id)
        if payment is None or debt is None:
            return False
        if payment.source_account_id:
            reverse_liability_payment(
                self._session,
                user_id,
                payment.source_account_id,
                payment.amount,
                payment.paid_on,
                debt.name,
            )
        payment.status = "voided"
        payment.void_reason = reason
        debt.current_balance += payment.amount - payment.overpayment_amount
        if debt.status != "archived":
            debt.status = "settled" if debt.current_balance == 0 else "active"
        self._session.flush()
        self._recalculate_credit_balance(debt)
        debt.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=debt.id,
                entity_type="payment",
                entity_id=payment.id,
                action="voided",
                details={"reason": reason},
            )
        )
        self._session.flush()
        return True

    def apply_credit_balance(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        amount: Decimal,
        idempotency_key: str,
        today: date,
    ) -> CycleData | None:
        debt = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        cycle = self._session.scalar(
            select(BillingCycleRecord)
            .where(
                BillingCycleRecord.user_id == user_id,
                BillingCycleRecord.debt_id == debt_id,
                BillingCycleRecord.id == cycle_id,
            )
            .with_for_update()
        )
        if debt is None or cycle is None:
            return None
        existing = self._session.scalar(
            select(DebtPaymentRecord).where(
                DebtPaymentRecord.user_id == user_id,
                DebtPaymentRecord.debt_id == debt_id,
                DebtPaymentRecord.idempotency_key == idempotency_key,
            )
        )
        if existing:
            if (
                existing.amount != amount
                or existing.kind != "credit_apply"
                or existing.cycle_id != cycle_id
            ):
                raise LiabilityConflictError("La clave de idempotencia ya se usó con otros datos")
            return self._cycle_data(cycle, today)
        self._ensure_not_archived(debt)
        if debt.credit_balance < amount or debt.current_balance < amount:
            return None
        debt.current_balance = max(Decimal("0"), debt.current_balance - amount)
        if debt.current_balance == 0 and debt.status == "active":
            debt.status = "settled"
        payment = DebtPaymentRecord(
            user_id=user_id,
            debt_id=debt.id,
            cycle_id=cycle.id,
            idempotency_key=idempotency_key,
            amount=amount,
            paid_on=today,
            kind="credit_apply",
            overpayment_amount=Decimal("0"),
            note="Aplicación de saldo a favor",
        )
        debt.version += 1
        self._session.add(payment)
        self._session.flush()
        self._recalculate_credit_balance(debt)
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=debt.id,
                entity_type="credit_balance",
                entity_id=payment.id,
                action="applied",
                details={"amount": str(amount)},
            )
        )
        self._session.flush()
        return self._cycle_data(cycle, today)

    def update_payment(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID, values: dict[str, object]
    ) -> PaymentData | None:
        payment, debt = self._locked_payment(user_id, debt_id, payment_id)
        if payment is None or debt is None:
            return None
        if payment.kind == "credit_apply":
            raise LiabilityConflictError(
                "Una aplicación de saldo a favor no se edita; anúlala y vuelve a aplicarla"
            )
        old_applied = payment.amount - payment.overpayment_amount
        debt.current_balance += old_applied
        if debt.current_balance > 0 and debt.status == "settled":
            debt.status = "active"
        if payment.source_account_id:
            reverse_liability_payment(
                self._session,
                user_id,
                payment.source_account_id,
                payment.amount,
                payment.paid_on,
                debt.name,
            )
        amount = Decimal(str(values.get("amount", payment.amount)))
        paid_on_value = values.get("paid_on", payment.paid_on)
        if not isinstance(paid_on_value, date):
            raise LiabilityConflictError("La fecha del pago no es válida")
        paid_on = paid_on_value
        raw_source = values.get("source_account_id", payment.source_account_id)
        source_account_id = UUID(str(raw_source)) if raw_source else None
        if source_account_id:
            record_liability_payment(
                self._session, user_id, source_account_id, amount, paid_on, debt.name
            )
        note = self._valid_note(values.get("note", payment.note))
        overpayment = max(Decimal("0"), amount - debt.current_balance)
        debt.current_balance -= amount - overpayment
        if debt.current_balance == 0 and debt.status == "active":
            debt.status = "settled"
        payment.amount = amount
        payment.paid_on = paid_on
        payment.source_account_id = source_account_id
        payment.kind = str(values.get("kind", payment.kind))
        payment.note = note
        payment.overpayment_amount = overpayment
        self._session.flush()
        self._recalculate_credit_balance(debt)
        debt.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=debt_id,
                entity_type="payment",
                entity_id=payment.id,
                action="updated",
                details={"amount": str(amount)},
            )
        )
        self._session.flush()
        self._session.refresh(payment)
        return self._payment_data(payment)

    def _locked_payment(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID
    ) -> tuple[DebtPaymentRecord | None, DebtRecord | None]:
        """Bloquea un pago activo y su deuda (en ese orden) para modificarlos."""
        payment = self._session.scalar(
            select(DebtPaymentRecord)
            .where(
                DebtPaymentRecord.user_id == user_id,
                DebtPaymentRecord.debt_id == debt_id,
                DebtPaymentRecord.id == payment_id,
                DebtPaymentRecord.status == "active",
            )
            .with_for_update()
        )
        debt = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        return payment, debt

    @staticmethod
    def _ensure_not_archived(debt: DebtRecord) -> None:
        if debt.status == "archived":
            raise LiabilityConflictError("La deuda está archivada; reactívala para abonar")

    @staticmethod
    def _valid_note(note: object) -> str | None:
        if note is not None and not isinstance(note, str):
            raise LiabilityConflictError("La nota del pago no es válida")
        return note

    def _recalculate_credit_balance(self, debt: DebtRecord) -> None:
        overpayment = self._session.scalar(
            select(func.coalesce(func.sum(DebtPaymentRecord.overpayment_amount), 0)).where(
                DebtPaymentRecord.user_id == debt.user_id,
                DebtPaymentRecord.debt_id == debt.id,
                DebtPaymentRecord.status == "active",
            )
        ) or Decimal("0")
        applied = self._session.scalar(
            select(func.coalesce(func.sum(DebtPaymentRecord.amount), 0)).where(
                DebtPaymentRecord.user_id == debt.user_id,
                DebtPaymentRecord.debt_id == debt.id,
                DebtPaymentRecord.status == "active",
                DebtPaymentRecord.kind == "credit_apply",
            )
        ) or Decimal("0")
        credit = debt.initial_credit_balance + overpayment - applied
        if credit < 0:
            raise LiabilityConflictError(
                "El excedente de este pago ya se usó; anula primero la aplicación de saldo a favor"
            )
        debt.credit_balance = credit

    @staticmethod
    def _payment_data(record: DebtPaymentRecord) -> PaymentData:
        return payment_to_data(record)
