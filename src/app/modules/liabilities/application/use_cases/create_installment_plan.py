from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.services import require_debt
from app.modules.liabilities.domain.debt import DebtKind
from app.modules.liabilities.domain.exceptions import LiabilityValidationError
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateInstallmentPlanUseCase:
    """Crea un plan de meses sin intereses en una tarjeta."""

    def __init__(self, repository: LiabilityRepository, uow: AbstractUnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID, values: dict[str, object]) -> dict[str, object]:
        term_months = values.get("term_months")
        installment_amount = values.get("installment_amount")
        original_amount = values.get("original_amount")
        with self._uow:
            debt = require_debt(self._repository, user_id, debt_id)
            if debt.kind != DebtKind.CREDIT_CARD.value:
                raise LiabilityValidationError("Los planes MSI solo aplican a tarjetas")
            if (
                not isinstance(term_months, int)
                or installment_amount is None
                or original_amount is None
            ):
                raise LiabilityValidationError("Faltan datos del plan MSI")
            if term_months * Decimal(str(installment_amount)) < Decimal(str(original_amount)):
                raise LiabilityValidationError(
                    "El plazo y la mensualidad no cubren el monto original"
                )
            plan = self._repository.create_installment_plan(user_id, debt_id, values)
            self._uow.commit()
        return plan
