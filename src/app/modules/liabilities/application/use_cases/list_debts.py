from uuid import UUID

from app.modules.liabilities.application.dtos import DebtPageOutput, ListDebtsQuery
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import build_detail
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class ListDebtsUseCase:
    """Pagina las deudas del usuario con su ciclo vigente (que se crea si falta)."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID, query: ListDebtsQuery) -> DebtPageOutput:
        with self._uow:
            debts, total = self._repository.list_debts(
                user_id, query.kinds, query.status, query.limit, query.offset
            )
            items = [build_detail(self._repository, self._clock, user_id, d) for d in debts]
            self._uow.commit()
        end = query.offset + query.limit
        return DebtPageOutput(items, total, str(end) if end < total else None)
