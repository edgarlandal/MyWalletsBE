from datetime import date
from uuid import UUID

from sqlalchemy import or_, select

from app.modules.liabilities.domain.calendar import next_statement_date
from app.modules.liabilities.domain.entities import DebtData, NotificationData
from app.modules.liabilities.domain.exceptions import LiabilityNotFoundError
from app.modules.liabilities.infrastructure.cycle_repository import SqlAlchemyCycleRepository
from app.modules.liabilities.infrastructure.models import (
    BillingCycleRecord,
    DebtNotificationRecord,
    DebtRecord,
    ReminderSettingsRecord,
)
from app.modules.liabilities.infrastructure.notification_sender import InAppNotificationSender


class SqlAlchemyNotificationRepository(SqlAlchemyCycleRepository):
    """Recordatorios y avisos de los ciclos."""

    def list_notifications(self, user_id: UUID, today: date) -> list[NotificationData]:
        records = self._session.scalars(
            select(DebtNotificationRecord)
            .where(
                DebtNotificationRecord.user_id == user_id,
                or_(
                    DebtNotificationRecord.snoozed_until.is_(None),
                    DebtNotificationRecord.snoozed_until <= today,
                ),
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
        self._session.flush()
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
        self._session.flush()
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
        self._session.flush()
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
        if (
            settings
            and settings.high_utilization_threshold
            and debt.credit_limit
            and debt.current_balance / debt.credit_limit >= settings.high_utilization_threshold
        ):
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
        self._session.flush()
        return count

    def _record_for(self, debt: DebtData) -> DebtRecord:
        record = self._session.scalar(
            select(DebtRecord).where(
                DebtRecord.user_id == debt.user_id,
                DebtRecord.id == debt.id,
            )
        )
        if record is None:
            raise LiabilityNotFoundError
        return record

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
