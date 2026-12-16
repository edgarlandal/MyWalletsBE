from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import current_cycle, require_debt
from app.modules.liabilities.domain.entities import CycleData, DebtData, PaymentData
from app.modules.liabilities.domain.exceptions import (
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class RegisterPaymentUseCase:
    """Registra un pago en un ciclo (el vigente si no se indica) de forma idempotente."""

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
        cycle_id: UUID | None,
        values: dict[str, object],
        idempotency_key: str,
    ) -> PaymentData:
        with self._uow:
            if cycle_id is None:
                cycle_id = self._current_cycle_id(user_id, debt_id)
            debt = require_debt(self._repository, user_id, debt_id, lock=True)
            cycle = self._find_cycle(user_id, debt, cycle_id)
            self._validate(debt, values)
            payment = self._repository.register_payment(
                user_id, debt, cycle, values, idempotency_key
            )
            self._uow.commit()
        return payment

    def _current_cycle_id(self, user_id: UUID, debt_id: UUID) -> UUID:
        debt = require_debt(self._repository, user_id, debt_id)
        cycle = current_cycle(self._repository, self._clock, user_id, debt)
        if cycle is None:
            raise LiabilityValidationError("Esta deuda no tiene calendario de corte y pago")
        return cycle.id

    def _find_cycle(self, user_id: UUID, debt: DebtData, cycle_id: UUID) -> CycleData:
        today = self._clock.today(debt.timezone)
        cycles = self._repository.list_cycles(user_id, debt.id, today)
        cycle = next((item for item in cycles if item.id == cycle_id), None)
        if cycle is None:
            raise LiabilityNotFoundError
        return cycle

    def _validate(self, debt: DebtData, values: dict[str, object]) -> None:
        paid_on = values["paid_on"]
        if not isinstance(paid_on, date):
            raise LiabilityValidationError("La fecha de pago no es válida")
        if paid_on > self._clock.today(debt.timezone):
            raise LiabilityValidationError("La fecha de pago no puede ser futura")
        if Decimal(str(values["amount"])) <= 0:
            raise LiabilityValidationError("El monto del pago debe ser mayor que cero")
