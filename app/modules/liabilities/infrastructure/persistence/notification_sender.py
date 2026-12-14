from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.liabilities.infrastructure.persistence.models import DebtNotificationRecord


class InAppNotificationSender:
    """Persists an in-app notification once for its idempotency tuple."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def send_in_app(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        notice_type: str,
        offset_days: int,
        title: str,
        message: str,
        due_date: date,
    ) -> bool:
        existing = self._session.scalar(
            select(DebtNotificationRecord.id).where(
                DebtNotificationRecord.user_id == user_id,
                DebtNotificationRecord.debt_id == debt_id,
                DebtNotificationRecord.cycle_id == cycle_id,
                DebtNotificationRecord.type == notice_type,
                DebtNotificationRecord.offset_days == offset_days,
            )
        )
        if existing:
            return False
        self._session.add(
            DebtNotificationRecord(
                user_id=user_id,
                debt_id=debt_id,
                cycle_id=cycle_id,
                type=notice_type,
                offset_days=offset_days,
                title=title,
                message=message,
                due_date=due_date,
            )
        )
        self._session.flush()
        return True
