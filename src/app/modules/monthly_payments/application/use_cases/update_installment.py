from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.monthly_payments.application.ports import DebtGateway
from app.modules.monthly_payments.application.services import lock_plan
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.months import month_start
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class UpdateInstallmentUseCase:
    """Edita monto y mes de un renglón manual pendiente; no afecta la deuda."""

    def __init__(
        self, repository: MonthlyPaymentRepository, debts: DebtGateway, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._debts = debts
        self._uow = uow

    def execute(self, user_id: UUID, installment_id: UUID, amount: Decimal, month: date) -> Plan:
        with self._uow:
            # Bloquea la deuda aunque no la cambie: serializa con un pago simultáneo del renglón.
            plan = lock_plan(self._repository, self._debts, user_id, installment_id=installment_id)
            plan.ensure_open()
            plan.edit_installment(installment_id, amount, month_start(month))
            self._repository.save(plan)
            self._uow.commit()
        return plan
