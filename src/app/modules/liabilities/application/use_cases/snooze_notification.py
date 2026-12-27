from datetime import date
from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import DEFAULT_TIMEZONE
from app.modules.liabilities.domain.exceptions import (
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class SnoozeNotificationUseCase:
    """Pospone una notificación hasta una fecha futura."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID, notification_id: UUID, until: date) -> None:
        if until <= self._clock.today(DEFAULT_TIMEZONE):
            raise LiabilityValidationError("La fecha para posponer debe ser futura")
        with self._uow:
            if not self._repository.snooze_notification(user_id, notification_id, until):
                raise LiabilityNotFoundError
            self._uow.commit()
