from uuid import UUID

from app.modules.liabilities.application.dtos import StatementInput
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import CycleData
from app.modules.liabilities.domain.exceptions import (
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class SetStatementUseCase:
    """Captura saldo al corte, pago mínimo y pago para no generar intereses de un ciclo."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(
        self, user_id: UUID, debt_id: UUID, cycle_id: UUID, data: StatementInput
    ) -> CycleData:
        balance, minimum = data.statement_balance, data.minimum_payment
        no_interest = data.no_interest_payment
        if min(balance, minimum, no_interest) < 0 or minimum > no_interest or no_interest > balance:
            raise LiabilityValidationError(
                "Verifica saldo al corte, pago mínimo y pago para no generar intereses"
            )
        with self._uow:
            debt = require_debt(self._repository, user_id, debt_id)
            today = self._clock.today(debt.timezone)
            cycle = self._repository.set_statement(
                user_id, debt_id, cycle_id, balance, minimum, no_interest, today
            )
            if cycle is None:
                raise LiabilityNotFoundError
            self._uow.commit()
        return cycle
