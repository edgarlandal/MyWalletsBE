from decimal import Decimal

from app.modules.monthly_payments.application.dtos import MonthPaymentInput
from app.modules.monthly_payments.application.ports import AccountGateway, Clock, DebtGateway
from app.modules.monthly_payments.application.services import adjust_debt, ensure_not_future
from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentConflictError
from app.modules.monthly_payments.domain.months import month_start
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class PayMonthUseCase:
    """Paga todos los renglones pendientes de una deuda en un mes, con un solo cargo a cuenta."""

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

    def execute(self, data: MonthPaymentInput) -> list[Plan]:
        ensure_not_future(data.paid_on, self._clock)
        month = month_start(data.month)
        with self._uow:
            self._debts.get_for_update(data.user_id, data.debt_id)
            plans = self._repository.list_plans(data.user_id, data.debt_id, PlanStatus.ACTIVE)
            touched = [plan for plan in plans if plan.pending_in(month)]
            if not touched:
                raise MonthlyPaymentConflictError("No hay mensualidades pendientes en ese mes")
            total = Decimal("0")
            released = Decimal("0")
            for plan in touched:
                for installment in plan.pending_in(month):
                    installment.pay(installment.amount, data.paid_on, data.source_account_id)
                    total += installment.amount
                plan.refresh_status()
                if plan.status is PlanStatus.COMPLETED:
                    released += plan.monthly_contribution
            if data.source_account_id is not None:
                self._accounts.withdraw(
                    data.user_id,
                    data.source_account_id,
                    total,
                    data.paid_on,
                    f"Mensualidades {month:%Y-%m}",
                )
            adjust_debt(
                self._debts,
                data.user_id,
                data.debt_id,
                total_delta=-total,
                monthly_delta=-released,
            )
            for plan in touched:
                self._repository.save(plan)
            self._uow.commit()
        return touched
