from collections.abc import Collection
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.finance.public_api import record_liability_payment, reverse_liability_payment
from app.modules.liabilities.application.dto import (
    CycleData,
    DebtData,
    NotificationData,
    PaymentData,
)
from app.modules.liabilities.domain.calendar import (
    current_statement_date,
    next_due_date,
    next_statement_date,
)
from app.modules.liabilities.domain.cycles import BillingCycle
from app.modules.liabilities.domain.errors import LiabilityConflict, LiabilityNotFound
from app.modules.liabilities.infrastructure.persistence.mappers import debt_to_data, payment_to_data
from app.modules.liabilities.infrastructure.persistence.models import (
    BillingCycleRecord,
    DebtAuditRecord,
    DebtNotificationRecord,
    DebtPaymentRecord,
    DebtRecord,
    InstallmentPlanRecord,
    ReminderSettingsRecord,
)
from app.modules.liabilities.infrastructure.persistence.notification_sender import (
    InAppNotificationSender,
)


class SqlAlchemyLiabilityRepository:
    """SQLAlchemy implementation of liability persistence ports."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_debts(
        self,
        user_id: UUID,
        kinds: Collection[str] | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[DebtData], int]:
        query = select(DebtRecord).where(DebtRecord.user_id == user_id)
        if kinds:
            query = query.where(DebtRecord.kind.in_(list(kinds)))
        if status:
            query = query.where(DebtRecord.status == status)
        total = self._session.scalar(select(func.count()).select_from(query.subquery())) or 0
        records = self._session.scalars(
            query.order_by(DebtRecord.created_at.desc()).limit(limit).offset(offset)
        )
        return [self._debt_data(record) for record in records], total

    def get_debt(self, user_id: UUID, debt_id: UUID, lock: bool = False) -> DebtData | None:
        query = select(DebtRecord).where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
        if lock:
            query = query.with_for_update()
        record = self._session.scalar(query)
        return self._debt_data(record) if record else None

    def create_debt(
        self,
        user_id: UUID,
        values: dict[str, object],
        today: date,
        idempotency_key: str,
        idempotency_signature: str,
    ) -> DebtData:
        existing = self._session.scalar(
            select(DebtRecord).where(
                DebtRecord.user_id == user_id,
                DebtRecord.idempotency_key == idempotency_key,
            )
        )
        if existing:
            if existing.idempotency_signature != idempotency_signature:
                raise LiabilityConflict("La clave de idempotencia ya se usó con otros datos")
            return self._debt_data(existing)
        record = DebtRecord(
            user_id=user_id,
            idempotency_key=idempotency_key,
            idempotency_signature=idempotency_signature,
            **values,
        )
        self._session.add(record)
        self._session.flush()
        if record.statement_day and record.due_day:
            self._ensure_cycle(record, today)
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="created",
                details={"name": record.name, "kind": record.kind},
            )
        )
        self._session.commit()
        self._session.refresh(record)
        return self._debt_data(record)

    def update_debt(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> DebtData | None:
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        if record is None:
            return None
        if "current_balance" in values:
            record.last_manually_updated_at = datetime.now(UTC)
        before = {key: str(getattr(record, key)) for key in values}
        for key, value in values.items():
            setattr(record, key, value)
        record.last_manually_updated_at = datetime.now(UTC)
        record.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="updated",
                details={key: f"{before[key]} -> {value}" for key, value in values.items()},
            )
        )
        self._session.commit()
        self._session.refresh(record)
        return self._debt_data(record)

    def archive_debt(self, user_id: UUID, debt_id: UUID) -> bool:
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt_id)
            .with_for_update()
        )
        if record is None:
            return False
        record.status = "archived"
        record.version += 1
        self._session.add(
            DebtAuditRecord(
                user_id=user_id,
                debt_id=record.id,
                entity_type="debt",
                entity_id=record.id,
                action="archived",
                details={},
            )
        )
        self._session.commit()
        return True

    def get_current_cycle(self, user_id: UUID, debt: DebtData, today: date) -> CycleData | None:
        if debt.statement_day is None or debt.due_day is None:
            return None
        record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt.id)
            .with_for_update()
        )
        if record is None:
            return None
        cycle = self._ensure_cycle(record, today)
        self._session.commit()
        return self._cycle_data(cycle, today)

    def list_cycles(self, user_id: UUID, debt_id: UUID, today: date) -> list[CycleData]:
        records = self._session.scalars(
            select(BillingCycleRecord)
            .where(BillingCycleRecord.user_id == user_id, BillingCycleRecord.debt_id == debt_id)
            .order_by(BillingCycleRecord.statement_date.desc())
        )
        return [self._cycle_data(item, today) for item in records]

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
        self._session.commit()
        return self._cycle_data(cycle, today)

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
                raise LiabilityConflict("La clave de idempotencia ya se usó con otros datos")
            return self._payment_data(existing)
        debt_record = self._session.scalar(
            select(DebtRecord)
            .where(DebtRecord.user_id == user_id, DebtRecord.id == debt.id)
            .with_for_update()
        )
        if debt_record is None:
            raise LiabilityNotFound
        amount = Decimal(str(values["amount"]))
        overpayment = max(Decimal("0"), amount - debt_record.current_balance)
        paid_on = values["paid_on"]
        if not isinstance(paid_on, date):
            raise LiabilityConflict("La fecha del pago no es válida")
        source_account_id = values.get("source_account_id")
        plan_id = values.get("installment_plan_id")
        kind = str(values.get("kind", "regular"))
        plan = None
        if kind == "installment":
            if not isinstance(plan_id, UUID):
                raise LiabilityConflict("Selecciona un plan MSI válido")
            plan = (
                self._session.scalar(
                    select(InstallmentPlanRecord)
                    .where(
                        InstallmentPlanRecord.id == plan_id,
                        InstallmentPlanRecord.user_id == user_id,
                        InstallmentPlanRecord.debt_id == debt.id,
                    )
                    .with_for_update()
                )
                if plan_id
                else None
            )
            if plan is None or plan.payments_made >= plan.term_months:
                raise LiabilityConflict("El plan MSI no existe o ya terminó")
            plan.payments_made += 1
        elif plan_id is not None:
            raise LiabilityConflict("Solo un pago MSI puede asociarse a un plan")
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
            installment_plan_id=plan.id if plan else None,
            kind=kind,
            overpayment_amount=overpayment,
            note=values.get("note"),
        )
        debt_record.current_balance -= amount - overpayment
        self._session.flush()
        self._recalculate_credit_balance(debt_record)
        if debt_record.current_balance == 0 and debt_record.status == "active":
            debt_record.status = "settled"
        debt_record.version += 1
        self._session.add(payment)
        self._session.flush()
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
        self._session.commit()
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
        if payment.installment_plan_id:
            plan = self._session.scalar(
                select(InstallmentPlanRecord)
                .where(
                    InstallmentPlanRecord.id == payment.installment_plan_id,
                    InstallmentPlanRecord.user_id == user_id,
                )
                .with_for_update()
            )
            if plan is not None:
                plan.payments_made = max(0, plan.payments_made - 1)
        payment.status = "voided"
        payment.void_reason = reason
        debt.current_balance += payment.amount - payment.overpayment_amount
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
        self._session.commit()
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
                raise LiabilityConflict("La clave de idempotencia ya se usó con otros datos")
            return self._cycle_data(cycle, today)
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
        self._session.commit()
        return self._cycle_data(cycle, today)

    def update_payment(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID, values: dict[str, object]
    ) -> PaymentData | None:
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
            .where(
                DebtRecord.user_id == user_id,
                DebtRecord.id == debt_id,
            )
            .with_for_update()
        )
        if payment is None or debt is None:
            return None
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
        old_plan_id = payment.installment_plan_id
        new_plan_id = values.get("installment_plan_id", old_plan_id)
        new_kind = str(values.get("kind", payment.kind))
        old_is_installment = payment.kind == "installment"
        new_is_installment = new_kind == "installment"
        plan_changed = old_plan_id != new_plan_id or old_is_installment != new_is_installment
        if plan_changed:
            if old_plan_id:
                old_plan = self._session.scalar(
                    select(InstallmentPlanRecord)
                    .where(
                        InstallmentPlanRecord.id == old_plan_id,
                        InstallmentPlanRecord.user_id == user_id,
                    )
                    .with_for_update()
                )
                if old_plan:
                    old_plan.payments_made = max(0, old_plan.payments_made - 1)
        amount = Decimal(str(values.get("amount", payment.amount)))
        paid_on_value = values.get("paid_on", payment.paid_on)
        if not isinstance(paid_on_value, date):
            raise LiabilityConflict("La fecha del pago no es válida")
        paid_on = paid_on_value
        source_account_id = values.get("source_account_id", payment.source_account_id)
        if source_account_id is not None and not isinstance(source_account_id, UUID):
            source_account_id = UUID(str(source_account_id))
        if source_account_id:
            source_account_id = UUID(str(source_account_id))
            record_liability_payment(
                self._session, user_id, UUID(str(source_account_id)), amount, paid_on, debt.name
            )
        plan_id = values.get("installment_plan_id", old_plan_id)
        if new_is_installment:
            if plan_changed:
                if not isinstance(plan_id, UUID):
                    raise LiabilityConflict("Selecciona un plan MSI válido")
                plan = (
                    self._session.scalar(
                        select(InstallmentPlanRecord)
                        .where(
                            InstallmentPlanRecord.id == plan_id,
                            InstallmentPlanRecord.user_id == user_id,
                            InstallmentPlanRecord.debt_id == debt.id,
                        )
                        .with_for_update()
                    )
                    if plan_id
                    else None
                )
                if plan is None or plan.payments_made >= plan.term_months:
                    raise LiabilityConflict("El plan MSI no existe o ya terminó")
                plan.payments_made += 1
        elif plan_id is not None:
            raise LiabilityConflict("Solo un pago MSI puede asociarse a un plan")
        if plan_id is not None and not isinstance(plan_id, UUID):
            plan_id = UUID(str(plan_id))
        note = values.get("note", payment.note)
        if note is not None and not isinstance(note, str):
            raise LiabilityConflict("La nota del pago no es válida")
        overpayment = max(Decimal("0"), amount - debt.current_balance)
        debt.current_balance -= amount - overpayment
        if debt.current_balance == 0 and debt.status == "active":
            debt.status = "settled"
        payment.amount = amount
        payment.paid_on = paid_on
        payment.source_account_id = source_account_id
        payment.installment_plan_id = plan_id
        payment.kind = new_kind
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
        self._session.commit()
        self._session.refresh(payment)
        return self._payment_data(payment)

    def list_notifications(self, user_id: UUID) -> list[NotificationData]:
        records = self._session.scalars(
            select(DebtNotificationRecord)
            .where(
                DebtNotificationRecord.user_id == user_id,
            )
            .order_by(DebtNotificationRecord.due_date, DebtNotificationRecord.created_at.desc())
        )
        return [self._notification_data(item) for item in records]

    def mark_notification_read(self, user_id: UUID, notification_id: UUID) -> bool:
        record = self._session.scalar(
            select(DebtNotificationRecord)
            .where(
                DebtNotificationRecord.user_id == user_id,
                DebtNotificationRecord.id == notification_id,
            )
            .with_for_update()
        )
        if record is None:
            return False
        record.status = "read"
        self._session.commit()
        return True

    def snooze_notification(self, user_id: UUID, notification_id: UUID, until: date) -> bool:
        record = self._session.scalar(
            select(DebtNotificationRecord)
            .where(
                DebtNotificationRecord.user_id == user_id,
                DebtNotificationRecord.id == notification_id,
            )
            .with_for_update()
        )
        if record is None:
            return False
        record.status = "pending"
        record.snoozed_until = until
        self._session.commit()
        return True

    def reminder_settings(self, user_id: UUID, debt_id: UUID) -> dict[str, object] | None:
        record = self._session.scalar(
            select(ReminderSettingsRecord).where(
                ReminderSettingsRecord.user_id == user_id,
                ReminderSettingsRecord.debt_id == debt_id,
            )
        )
        if record is None:
            return None
        return {
            "debt_id": debt_id,
            "statement_offsets": record.statement_offsets,
            "due_offsets": record.due_offsets,
            "high_utilization_threshold": record.high_utilization_threshold,
            "enabled": record.enabled,
        }

    def save_reminder_settings(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> dict[str, object]:
        record = self._session.scalar(
            select(ReminderSettingsRecord)
            .where(
                ReminderSettingsRecord.user_id == user_id,
                ReminderSettingsRecord.debt_id == debt_id,
            )
            .with_for_update()
        )
        if record is None:
            record = ReminderSettingsRecord(user_id=user_id, debt_id=debt_id, **values)
            self._session.add(record)
        else:
            for key, value in values.items():
                setattr(record, key, value)
        self._session.commit()
        self._session.refresh(record)
        return {
            "debt_id": debt_id,
            "statement_offsets": record.statement_offsets,
            "due_offsets": record.due_offsets,
            "high_utilization_threshold": record.high_utilization_threshold,
            "enabled": record.enabled,
        }

    def generate_debt_notifications(self, user_id: UUID, debt: DebtData, today: date) -> int:
        settings = self._session.scalar(
            select(ReminderSettingsRecord).where(
                ReminderSettingsRecord.user_id == user_id,
                ReminderSettingsRecord.debt_id == debt.id,
            )
        )
        if settings is not None and not settings.enabled:
            return 0
        statement_offsets = settings.statement_offsets if settings else [7, 3, 1, 0]
        due_offsets = settings.due_offsets if settings else [7, 3, 1, 0]
        count = 0
        if debt.statement_day and debt.due_day:
            upcoming_statement = next_statement_date(today, debt.statement_day)
            statement_cycle = self._cycle_for_date(debt, upcoming_statement)
            for offset in statement_offsets:
                if (upcoming_statement - today).days == offset:
                    count += self._add_notification(
                        user_id,
                        debt,
                        statement_cycle,
                        "statement_cut_upcoming",
                        offset,
                        "Próximo corte",
                        f"El corte de {debt.name} es el {upcoming_statement.isoformat()}.",
                        upcoming_statement,
                    )
            current = self._ensure_cycle(self._record_for(debt), today)
            cycle = self._cycle_data(current, today)
            if cycle.status not in {"paid", "overpaid"}:
                for offset in due_offsets:
                    if (cycle.due_date - today).days == offset:
                        notice_type = "payment_due_today" if offset == 0 else "payment_due_upcoming"
                        count += self._add_notification(
                            user_id,
                            debt,
                            current,
                            notice_type,
                            offset,
                            "Pago próximo" if offset else "Pago hoy",
                            f"Revisa el pago de {debt.name} con fecha límite "
                            f"{cycle.due_date.isoformat()}.",
                            cycle.due_date,
                        )
                if today > cycle.due_date and cycle.status == "overdue":
                    count += self._add_notification(
                        user_id,
                        debt,
                        current,
                        "payment_overdue",
                        0,
                        "Pago vencido",
                        f"El pago mínimo de {debt.name} sigue pendiente.",
                        cycle.due_date,
                    )
        if settings and settings.high_utilization_threshold and debt.credit_limit:
            if debt.current_balance / debt.credit_limit >= settings.high_utilization_threshold:
                record = self._session.scalar(select(DebtRecord).where(DebtRecord.id == debt.id))
                if record:
                    current = self._ensure_cycle(record, today)
                    count += self._add_notification(
                        user_id,
                        debt,
                        current,
                        "high_utilization",
                        0,
                        "Uso alto de crédito",
                        f"{debt.name} superó el umbral de utilización configurado.",
                        today,
                    )
        self._session.commit()
        return count

    def list_installment_plans(self, user_id: UUID, debt_id: UUID) -> list[dict[str, object]]:
        records = self._session.scalars(
            select(InstallmentPlanRecord)
            .where(
                InstallmentPlanRecord.user_id == user_id,
                InstallmentPlanRecord.debt_id == debt_id,
            )
            .order_by(InstallmentPlanRecord.created_at.desc())
        )
        return [
            {
                "id": item.id,
                "name": item.name,
                "original_amount": item.original_amount,
                "installment_amount": item.installment_amount,
                "term_months": item.term_months,
                "payments_made": item.payments_made,
                "remaining_balance": max(
                    Decimal("0"),
                    item.original_amount - item.installment_amount * item.payments_made,
                ),
            }
            for item in records
        ]

    def create_installment_plan(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> dict[str, object]:
        record = InstallmentPlanRecord(user_id=user_id, debt_id=debt_id, **values)
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return {
            "id": record.id,
            "name": record.name,
            "original_amount": record.original_amount,
            "installment_amount": record.installment_amount,
            "term_months": record.term_months,
            "payments_made": record.payments_made,
            "remaining_balance": max(
                Decimal("0"),
                record.original_amount - record.installment_amount * record.payments_made,
            ),
        }

    def _ensure_cycle(self, debt: DebtRecord, today: date) -> BillingCycleRecord:
        if debt.statement_day is None or debt.due_day is None:
            raise LiabilityConflict("La deuda no tiene días de corte y pago configurados")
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

    def _record_for(self, debt: DebtData) -> DebtRecord:
        record = self._session.scalar(
            select(DebtRecord).where(
                DebtRecord.user_id == debt.user_id,
                DebtRecord.id == debt.id,
            )
        )
        if record is None:
            raise LiabilityNotFound
        return record

    def _cycle_for_date(self, debt: DebtData, statement_date: date) -> BillingCycleRecord:
        if debt.due_day is None:
            raise LiabilityConflict("La deuda no tiene un día de pago configurado")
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
        debt.credit_balance = max(Decimal("0"), Decimal(overpayment) - Decimal(applied))

    def _add_notification(
        self,
        user_id: UUID,
        debt: DebtData,
        cycle: BillingCycleRecord,
        notice_type: str,
        offset: int,
        title: str,
        message: str,
        due_date: date,
    ) -> int:
        return int(
            InAppNotificationSender(self._session).send_in_app(
                user_id,
                debt.id,
                cycle.id,
                notice_type,
                offset,
                title,
                message,
                due_date,
            )
        )

    def _cycle_data(self, record: BillingCycleRecord, today: date) -> CycleData:
        total_paid = self._session.scalar(
            select(func.coalesce(func.sum(DebtPaymentRecord.amount), 0)).where(
                DebtPaymentRecord.user_id == record.user_id,
                DebtPaymentRecord.cycle_id == record.id,
                DebtPaymentRecord.status == "active",
            )
        ) or Decimal("0")
        business_cycle = BillingCycle(
            record.statement_date,
            record.due_date,
            record.statement_balance,
            record.minimum_payment,
            record.no_interest_payment,
            Decimal(total_paid),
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
            Decimal(total_paid),
            business_cycle.remaining_no_interest,
            business_cycle.overpaid_amount,
            business_cycle.status.value,
        )

    @staticmethod
    def _debt_data(record: DebtRecord) -> DebtData:
        return debt_to_data(record)

    @staticmethod
    def _payment_data(record: DebtPaymentRecord) -> PaymentData:
        return payment_to_data(record)

    @staticmethod
    def _notification_data(record: DebtNotificationRecord) -> NotificationData:
        return NotificationData(
            record.id,
            record.type,
            record.debt_id,
            record.cycle_id,
            record.title,
            record.message,
            record.due_date,
            record.status,
            record.snoozed_until,
            record.created_at,
        )
