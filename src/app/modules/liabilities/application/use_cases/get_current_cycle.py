from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import current_cycle, require_debt
from app.modules.liabilities.domain.entities import CycleData
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class GetCurrentCycleUseCase:
    """Devuelve el ciclo de facturación vigente, creándolo si aún no existe."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID) -> CycleData | None:
        with self._uow:
            debt = require_debt(self._repository, user_id, debt_id)
            cycle = current_cycle(self._repository, self._clock, user_id, debt)
            self._uow.commit()
        return cycle
