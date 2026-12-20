from uuid import UUID

from app.modules.receivables.application.services import require_receivable
from app.modules.receivables.domain.repositories import ReceivableRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class DeleteReceivableUseCase:
    """Borra un registro (p. ej. capturado por error)."""

    def __init__(self, repository: ReceivableRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, receivable_id: UUID) -> None:
        with self._uow:
            receivable = require_receivable(self._repository, user_id, receivable_id)
            self._repository.delete(receivable)
            self._uow.commit()
