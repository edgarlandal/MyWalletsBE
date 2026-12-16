from collections.abc import Collection
from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.domain.exceptions import LiabilityNotFoundError
from app.modules.liabilities.domain.repositories import LiabilityRepository


class GetDebtUseCase:
    """Obtiene una deuda propia; con `kinds`, responde 404 si es de otro grupo de endpoints."""

    def __init__(self, repository: LiabilityRepository) -> None:
        self._repository = repository

    def execute(
        self, user_id: UUID, debt_id: UUID, kinds: Collection[str] | None = None
    ) -> DebtData:
        debt = require_debt(self._repository, user_id, debt_id)
        if kinds is not None and debt.kind not in kinds:
            raise LiabilityNotFoundError
        return debt
