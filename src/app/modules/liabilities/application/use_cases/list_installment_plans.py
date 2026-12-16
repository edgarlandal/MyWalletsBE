from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.repositories import LiabilityRepository


class ListInstallmentPlansUseCase:
    """Lista los planes a meses de una tarjeta."""

    def __init__(self, repository: LiabilityRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID, debt_id: UUID) -> list[dict[str, object]]:
        require_debt(self._repository, user_id, debt_id)
        return self._repository.list_installment_plans(user_id, debt_id)
