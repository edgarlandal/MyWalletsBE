from decimal import Decimal

from app.modules.monthly_payments.application.dtos import ManualPlanInput
from app.modules.monthly_payments.application.ports import Clock, DebtGateway
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.modules.monthly_payments.domain.months import month_start
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.modules.monthly_payments.domain.schedule import PlanKind
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateManualPlanUseCase:
    """Renglones escritos a mano: recordatorios sobre deuda ya registrada, no la suben."""

    def __init__(
        self,
        repository: MonthlyPaymentRepository,
        debts: DebtGateway,
        uow: AbstractUnitOfWork,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._debts = debts
        self._uow = uow
        self._clock = clock

    def execute(self, data: ManualPlanInput) -> Plan:
        if not data.rows:
            raise MonthlyPaymentValidationError("Agrega al menos un renglón")
        rows = sorted((month_start(month), amount) for month, amount in data.rows)
        with self._uow:
            self._debts.get_for_update(data.user_id, data.debt_id)
            plan = Plan.build(
                user_id=data.user_id,
                debt_id=data.debt_id,
                kind=PlanKind.MANUAL,
                description=data.description,
                principal=sum((amount for _, amount in rows), Decimal("0")),
                charge=Decimal("0"),
                amounts=[amount for _, amount in rows],
                first_month=rows[0][0],
            )
            for installment, (month, _) in zip(plan.installments, rows, strict=True):
                installment.month = month
            self._repository.add(plan)
            self._uow.commit()
        return plan
