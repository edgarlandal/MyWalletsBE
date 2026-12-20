from app.modules.receivables.application.dtos import CreateReceivableInput
from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.domain.repositories import ReceivableRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateReceivableUseCase:
    """Registra que alguien le debe una cantidad al usuario."""

    def __init__(self, repository: ReceivableRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, data: CreateReceivableInput) -> Receivable:
        receivable = Receivable(data.user_id, data.debtor, data.reason, data.amount)
        with self._uow:
            self._repository.add(receivable)
            self._uow.commit()
        return receivable
