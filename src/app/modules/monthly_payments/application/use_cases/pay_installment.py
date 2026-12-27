from app.modules.monthly_payments.application.dtos import PaymentInput, SettleInput
from app.modules.monthly_payments.application.ports import AccountGateway, Clock, DebtGateway
from app.modules.monthly_payments.application.services import (
    ensure_not_future,
    lock_plan,
    settle_installment,
)
from app.modules.monthly_payments.domain.entities import Plan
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
            plan = lock_plan(
                self._repository, self._debts, data.user_id, installment_id=data.installment_id
            )
            plan.ensure_open()
            installment = plan.installment(data.installment_id)
            amount = data.amount if data.amount is not None else installment.amount
            if data.source_account_id is not None:
                # Primero el retiro: si no hay saldo, la deuda no llega a tocarse.
                self._accounts.withdraw(
                    data.user_id,
                    data.source_account_id,
                    amount,
                    data.paid_on,
                    f"Mensualidad: {plan.description}",
                )
            settle = SettleInput(amount, data.paid_on, data.source_account_id)
            settle_installment(self._debts, plan, installment, settle)
            self._repository.save(plan)
            self._uow.commit()
        return plan
