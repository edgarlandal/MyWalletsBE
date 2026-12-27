from uuid import UUID

from app.modules.monthly_payments.application.ports import DebtGateway
from app.modules.monthly_payments.application.services import adjust_debt, lock_plan
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CancelPlanUseCase:
    """Cancela un plan sin pagos y revierte exactamente lo que sumó a la deuda."""

    def __init__(
        self, repository: MonthlyPaymentRepository, debts: DebtGateway, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._debts = debts
        self._uow = uow

    def execute(self, user_id: UUID, plan_id: UUID) -> None:
        with self._uow:
            plan = lock_plan(self._repository, self._debts, user_id, plan_id=plan_id)
            plan.cancel()
            adjust_debt(
                self._debts,
                user_id,
                plan.debt_id,
                total_delta=-plan.debt_contribution,
                monthly_delta=-plan.monthly_applied,
            )
            self._repository.save(plan)
            self._uow.commit()
