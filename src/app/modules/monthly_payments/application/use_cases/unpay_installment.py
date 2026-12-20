from uuid import UUID

from app.modules.monthly_payments.application.ports import AccountGateway, Clock, DebtGateway
from app.modules.monthly_payments.application.services import adjust_debt, lock_plan
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class UnpayInstallmentUseCase:
    """Deshace el pago de un renglón: revierte exactamente lo que movió y reembolsa la cuenta."""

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
            plan = lock_plan(self._repository, self._debts, user_id, installment_id=installment_id)
            plan.ensure_open()
            installment = plan.installment(installment_id)
            account_id = installment.source_account_id
            debt_applied, monthly_applied = installment.debt_applied, installment.monthly_applied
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
                total_delta=-debt_applied,
                monthly_delta=-monthly_applied,
            )
            self._repository.save(plan)
            self._uow.commit()
        return plan
