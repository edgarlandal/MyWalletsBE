from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import CycleData
from app.modules.liabilities.domain.exceptions import (
    LiabilityConflictError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class ApplyCreditBalanceUseCase:
    """Aplica saldo a favor de la tarjeta a un ciclo."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        amount: Decimal,
        idempotency_key: str,
    ) -> CycleData:
        if amount <= 0:
            raise LiabilityValidationError("El monto debe ser mayor que cero")
        with self._uow:
            debt = require_debt(self._repository, user_id, debt_id)
            today = self._clock.today(debt.timezone)
            cycle = self._repository.apply_credit_balance(
                user_id, debt_id, cycle_id, amount, idempotency_key, today
            )
            if cycle is None:
                raise LiabilityConflictError("No se pudo aplicar el saldo a favor solicitado")
            self._uow.commit()
        return cycle
