from datetime import date
from typing import Protocol
from uuid import UUID


class Clock(Protocol):
    def today(self, timezone: str) -> date: ...


class NotificationSender(Protocol):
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
    ) -> bool: ...
