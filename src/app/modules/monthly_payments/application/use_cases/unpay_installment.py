from uuid import UUID

from app.modules.monthly_payments.application.ports import AccountGateway, Clock, DebtGateway
from app.modules.monthly_payments.application.services import ZERO, adjust_debt, require_plan
from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class UnpayInstallmentUseCase:
    """Deshace el pago de un renglón: la deuda vuelve a subir y la cuenta recibe el reembolso."""

    def __init__(
        self,
        repository: MonthlyPaymentRepository,
        debts: DebtGateway,
        accounts: AccountGateway,
        uow: AbstractUnitOfWork,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._debts = debts
        self._accounts = accounts
        self._uow = uow
        self._clock = clock

    def execute(self, user_id: UUID, installment_id: UUID) -> Plan:
        with self._uow:
            plan = require_plan(self._repository, user_id, installment_id=installment_id)
            plan.ensure_open()
            self._debts.get_for_update(user_id, plan.debt_id)
            installment = plan.installment(installment_id)
            account_id = installment.source_account_id
            was_completed = plan.status is PlanStatus.COMPLETED
            refunded = installment.unpay()
            if account_id is not None:
                self._accounts.deposit(
                    user_id,
                    account_id,
                    refunded,
                    self._clock.today(),
                    f"Mensualidad desmarcada: {plan.description}",
                )
            plan.refresh_status()
            adjust_debt(
                self._debts,
                user_id,
                plan.debt_id,
                total_delta=refunded,
                monthly_delta=plan.monthly_contribution if was_completed else ZERO,
            )
            self._repository.save(plan)
            self._uow.commit()
        return plan
