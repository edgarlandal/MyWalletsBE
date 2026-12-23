from app.modules.monthly_payments.application.dtos import DeferralPlanInput
from app.modules.monthly_payments.application.ports import Clock, DebtGateway
from app.modules.monthly_payments.application.services import adjust_debt, validate_term
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.modules.monthly_payments.domain.months import add_months, month_start
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.modules.monthly_payments.domain.schedule import (
    ChargeType,
    PlanKind,
    deferral_charge,
    split_evenly,
)
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateDeferralPlanUseCase:
    """Difiere deuda existente a meses: solo el cargo sube la deuda total."""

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

    def execute(self, data: DeferralPlanInput) -> Plan:
        if data.principal <= 0:
            raise MonthlyPaymentValidationError("El monto diferido debe ser mayor que cero")
        validate_term(data.term_months)
        charge_type = ChargeType(data.charge_type)
        charge = deferral_charge(data.principal, charge_type, data.charge_value)
        first_month = month_start(
            data.first_month or add_months(month_start(self._clock.today()), 1)
        )
        with self._uow:
            debt = self._debts.get_for_update(data.user_id, data.debt_id)
            if data.principal > debt.total_debt:
                raise MonthlyPaymentValidationError("No puedes diferir más que tu deuda total")
            plan = Plan.build(
                user_id=data.user_id,
                debt_id=data.debt_id,
                kind=PlanKind.DEFERRAL,
                description=data.description,
                principal=data.principal,
                charge=charge,
                amounts=split_evenly(data.principal + charge, data.term_months),
                first_month=first_month,
                charge_type=charge_type,
                charge_value=data.charge_value,
            )
            _, plan.monthly_applied = adjust_debt(
                self._debts,
                data.user_id,
                data.debt_id,
                total_delta=charge,
                monthly_delta=plan.monthly_share,
            )
            self._repository.add(plan)
            self._uow.commit()
        return plan
