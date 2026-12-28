from dataclasses import asdict
from decimal import Decimal
from uuid import UUID

from app.modules.liabilities.application.dtos import DebtDetailOutput
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import (
    build_detail,
    check_profile,
    require_debt,
    validate_debt_values,
)
from app.modules.liabilities.domain.exceptions import (
    LiabilityConflictError,
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork

BALANCE_FIELDS = {"current_balance", "monthly_payment"}


class UpdateDebtUseCase:
    """Edita una deuda con control de versión optimista."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self, user_id: UUID, debt_id: UUID, values: dict[str, object]) -> DebtDetailOutput:
        with self._uow:
            debt = require_debt(self._repository, user_id, debt_id, lock=True)
            expected_version = values.pop("expected_version", None)
            if expected_version is not None and expected_version != debt.version:
                raise LiabilityConflictError(
                    "La deuda cambió desde que se cargó; actualiza y vuelve a intentar"
                )
            if values:
                merged = {**asdict(debt), **values}
                if values.keys() & {"status", "current_balance"}:
                    owes = Decimal(str(merged["current_balance"])) > 0
                    if owes and values.get("status") == "settled":
                        raise LiabilityValidationError(
                            "Solo se puede liquidar una deuda con saldo 0"
                        )
                    if owes and merged["status"] == "settled":
                        values["status"] = "active"
                validate_debt_values(merged)
                # Solo al tocar saldo o pago mensual: los abonos pueden dejar la deuda
                # por debajo del pago mensual y eso no debe bloquear otras ediciones.
                check_profile(merged, check_monthly_payment=bool(values.keys() & BALANCE_FIELDS))
            updated = self._repository.update_debt(user_id, debt_id, values)
            if updated is None:
                raise LiabilityNotFoundError
            detail = build_detail(self._repository, self._clock, user_id, updated)
            self._uow.commit()
        return detail
