from uuid import UUID

from app.modules.liabilities.domain.exceptions import LiabilityNotFoundError
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class VoidPaymentUseCase:
    """Anula un pago y revierte su efecto en la deuda y en la cuenta de origen."""

    def __init__(self, repository: LiabilityRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID, payment_id: UUID, reason: str) -> None:
        with self._uow:
            if not self._repository.void_payment(user_id, debt_id, payment_id, reason):
                raise LiabilityNotFoundError
            self._uow.commit()
