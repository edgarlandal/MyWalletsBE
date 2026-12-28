from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import DEFAULT_TIMEZONE
from app.modules.liabilities.domain.entities import NotificationData
from app.modules.liabilities.domain.repositories import LiabilityRepository


class ListNotificationsUseCase:
    """Lista las notificaciones del usuario, sin las que pospuso para después."""

    def __init__(self, repository: LiabilityRepository, clock: Clock) -> None:
        self._repository = repository
        self._clock = clock

    def execute(self, user_id: UUID) -> list[NotificationData]:
        return self._repository.list_notifications(user_id, self._clock.today(DEFAULT_TIMEZONE))
