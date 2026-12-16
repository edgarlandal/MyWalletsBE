from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.repositories import LiabilityRepository

DEFAULT_OFFSETS = (7, 3, 1, 0)


class GetReminderSettingsUseCase:
    """Devuelve la configuración de recordatorios de una deuda o la predeterminada."""

    def __init__(self, repository: LiabilityRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID, debt_id: UUID) -> dict[str, object]:
        require_debt(self._repository, user_id, debt_id)
        return self._repository.reminder_settings(user_id, debt_id) or {
            "debt_id": debt_id,
            "statement_offsets": list(DEFAULT_OFFSETS),
            "due_offsets": list(DEFAULT_OFFSETS),
            "high_utilization_threshold": None,
            "enabled": True,
        }
