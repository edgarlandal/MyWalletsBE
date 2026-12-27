from uuid import UUID

from app.modules.monthly_payments.application.services import require_plan
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository


class GetPlanUseCase:
    """Un plan con sus renglones."""

    def __init__(self, repository: MonthlyPaymentRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID, plan_id: UUID) -> Plan:
        return require_plan(self._repository, user_id, plan_id=plan_id)
