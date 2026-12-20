from app.modules.monthly_payments.application.dtos import PaymentInput
from app.modules.monthly_payments.application.ports import AccountGateway, Clock, DebtGateway
from app.modules.monthly_payments.application.services import (
    ZERO,
    adjust_debt,
    ensure_not_future,
    require_plan,
)
from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class PayInstallmentUseCase:
    """Marca un renglón como pagado; baja la deuda y, si se indica, descuenta de una cuenta."""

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

    def execute(self, data: PaymentInput) -> Plan:
        ensure_not_future(data.paid_on, self._clock)
        with self._uow:
            plan = require_plan(self._repository, data.user_id, installment_id=data.installment_id)
            plan.ensure_open()
            self._debts.get_for_update(data.user_id, plan.debt_id)
            installment = plan.installment(data.installment_id)
            amount = data.amount if data.amount is not None else installment.amount
            installment.pay(amount, data.paid_on, data.source_account_id)
            if data.source_account_id is not None:
                self._accounts.withdraw(
                    data.user_id,
                    data.source_account_id,
                    amount,
                    data.paid_on,
                    f"Mensualidad: {plan.description}",
                )
            plan.refresh_status()
            completed = plan.status is PlanStatus.COMPLETED
            adjust_debt(
                self._debts,
                data.user_id,
                plan.debt_id,
                total_delta=-amount,
                monthly_delta=-plan.monthly_contribution if completed else ZERO,
            )
            self._repository.save(plan)
            self._uow.commit()
        return plan
