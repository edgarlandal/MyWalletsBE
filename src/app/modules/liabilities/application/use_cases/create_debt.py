from uuid import UUID

from app.modules.liabilities.application.dtos import DebtDetailOutput
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.application.services import (
    DEFAULT_TIMEZONE,
    build_detail,
    check_profile,
    ensure_valid_timezone,
    idempotency_signature,
    validate_debt_values,
)
from app.modules.liabilities.domain.debt import DebtKind
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateDebtUseCase:
    """Registra una deuda; la misma llave de idempotencia con los mismos datos la devuelve."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(
        self, user_id: UUID, values: dict[str, object], idempotency_key: str
    ) -> DebtDetailOutput:
        validate_debt_values(values)
        if values.get("revolving") is None:
            values["revolving"] = values.get("kind") == DebtKind.CREDIT_CARD.value
        check_profile(values, check_monthly_payment=True)
        timezone = str(values.get("timezone", DEFAULT_TIMEZONE))
        ensure_valid_timezone(timezone)
        signature = idempotency_signature(values)
        with self._uow:
            debt = self._repository.create_debt(
                user_id, values, self._clock.today(timezone), idempotency_key, signature
            )
            detail = build_detail(self._repository, self._clock, user_id, debt)
            self._uow.commit()
        return detail
