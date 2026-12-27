from uuid import UUID

from app.modules.liabilities.domain.exceptions import LiabilityNotFoundError
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class MarkNotificationReadUseCase:
    """Marca una notificación como leída."""

    def __init__(self, repository: LiabilityRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, notification_id: UUID) -> None:
        with self._uow:
            if not self._repository.mark_notification_read(user_id, notification_id):
                raise LiabilityNotFoundError
            self._uow.commit()
