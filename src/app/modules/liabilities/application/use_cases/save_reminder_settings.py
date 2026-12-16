from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class SaveReminderSettingsUseCase:
    """Guarda la configuración de recordatorios de una deuda."""

    def __init__(self, repository: LiabilityRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID, values: dict[str, object]) -> dict[str, object]:
        with self._uow:
            require_debt(self._repository, user_id, debt_id)
            settings = self._repository.save_reminder_settings(user_id, debt_id, values)
            self._uow.commit()
        return settings
