from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import CycleData
from app.modules.liabilities.domain.repositories import LiabilityRepository


class ListCyclesUseCase:
    """Lista los ciclos de facturación de una deuda."""

    def __init__(self, repository: LiabilityRepository, clock: Clock) -> None:
        self._repository = repository
        self._clock = clock

    def execute(self, user_id: UUID, debt_id: UUID) -> list[CycleData]:
        debt = require_debt(self._repository, user_id, debt_id)
        return self._repository.list_cycles(user_id, debt_id, self._clock.today(debt.timezone))
