from decimal import Decimal
from uuid import UUID

from app.modules.receivables.application.services import require_receivable
from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.domain.repositories import ReceivableRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class RegisterPaymentUseCase:
    """Resta un abono de lo que le deben al usuario."""

    def __init__(self, repository: ReceivableRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, receivable_id: UUID, amount: Decimal) -> Receivable:
        with self._uow:
            receivable = require_receivable(self._repository, user_id, receivable_id)
            receivable.register_payment(amount)
            self._repository.save(receivable)
            self._uow.commit()
        return receivable
