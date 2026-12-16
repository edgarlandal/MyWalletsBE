from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.entities import PaymentData
from app.modules.liabilities.domain.exceptions import (
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class UpdatePaymentUseCase:
    """Corrige monto, fecha, origen o tipo de un pago registrado."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID, values: dict[str, object]
    ) -> PaymentData:
        if not values:
            raise LiabilityValidationError("Indica al menos un campo para actualizar")
        if "amount" in values and Decimal(str(values["amount"])) <= 0:
            raise LiabilityValidationError("El monto debe ser mayor que cero")
        with self._uow:
            if "paid_on" in values:
                debt = require_debt(self._repository, user_id, debt_id)
                paid_on = values["paid_on"]
                if isinstance(paid_on, date) and paid_on > self._clock.today(debt.timezone):
                    raise LiabilityValidationError("La fecha de pago no puede ser futura")
            payment = self._repository.update_payment(user_id, debt_id, payment_id, values)
            if payment is None:
                raise LiabilityNotFoundError
            self._uow.commit()
        return payment
