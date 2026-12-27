from uuid import UUID

from app.modules.liabilities.domain.entities import NotificationData
from app.modules.liabilities.domain.repositories import LiabilityRepository


class ListNotificationsUseCase:
    """Lista las notificaciones del usuario."""

    def __init__(self, repository: LiabilityRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID) -> list[NotificationData]:
        return self._repository.list_notifications(user_id)
