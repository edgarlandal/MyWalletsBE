from uuid import UUID

from app.modules.liabilities.domain.exceptions import LiabilityNotFoundError
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class ArchiveDebtUseCase:
    """Archiva una deuda propia."""

    def __init__(self, repository: LiabilityRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID) -> None:
        with self._uow:
            if not self._repository.archive_debt(user_id, debt_id):
                raise LiabilityNotFoundError
            self._uow.commit()
