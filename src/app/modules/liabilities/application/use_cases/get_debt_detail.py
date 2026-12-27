from uuid import UUID

from app.modules.liabilities.application.dtos import DebtDetailOutput
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import build_detail
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class GetDebtDetailUseCase:
    """Completa una deuda con su ciclo vigente y fechas próximas."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID, debt: DebtData) -> DebtDetailOutput:
        with self._uow:
            detail = build_detail(self._repository, self._clock, user_id, debt)
            self._uow.commit()
        return detail
