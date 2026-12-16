from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import PaymentData
from app.modules.liabilities.domain.repositories import LiabilityRepository


class ListPaymentsUseCase:
    """Lista los pagos de una deuda, opcionalmente de un solo ciclo."""

    def __init__(self, repository: LiabilityRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID, debt_id: UUID, cycle_id: UUID | None) -> list[PaymentData]:
        require_debt(self._repository, user_id, debt_id)
        return self._repository.list_payments(user_id, debt_id, cycle_id)
