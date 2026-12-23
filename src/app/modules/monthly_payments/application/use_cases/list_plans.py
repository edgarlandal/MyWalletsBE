from uuid import UUID

from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository


class ListPlansUseCase:
    """Planes del usuario, opcionalmente por deuda y estado."""

    def __init__(self, repository: MonthlyPaymentRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID, debt_id: UUID | None, status: str | None) -> list[Plan]:
        plan_status = PlanStatus(status) if status else None
        return self._repository.list_plans(user_id, debt_id, plan_status)
