from app.modules.monthly_payments.application.dtos import PurchasePlanInput
from app.modules.monthly_payments.application.ports import Clock, DebtGateway
from app.modules.monthly_payments.application.services import adjust_debt, validate_term
from app.modules.monthly_payments.domain.entities import Plan
from app.modules.monthly_payments.domain.exceptions import MonthlyPaymentValidationError
from app.modules.monthly_payments.domain.months import add_months, month_start
from app.modules.monthly_payments.domain.repositories import MonthlyPaymentRepository
from app.modules.monthly_payments.domain.schedule import InterestMethod, PlanKind, purchase_amounts
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreatePurchasePlanUseCase:
    """Compra a meses: la deuda sube por el total a pagar (con intereses)."""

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

    def execute(self, data: PurchasePlanInput) -> Plan:
        if data.purchase_date > self._clock.today():
            raise MonthlyPaymentValidationError("La fecha de compra no puede ser futura")
        if data.total <= 0:
            raise MonthlyPaymentValidationError("El total de la compra debe ser mayor que cero")
        validate_term(data.term_months)
        purchase_month = month_start(data.purchase_date)
        first_month = month_start(data.first_month or add_months(purchase_month, 1))
        if first_month < purchase_month:
            raise MonthlyPaymentValidationError("El primer mes no puede ser antes de la compra")
        method = InterestMethod(data.method) if data.method else None
        amounts = purchase_amounts(data.total, data.term_months, data.annual_rate, method)
        with self._uow:
            plan = Plan.build(
                user_id=data.user_id,
                debt_id=data.debt_id,
                kind=PlanKind.PURCHASE,
                description=data.description,
                principal=data.total,
                charge=sum(amounts) - data.total,
                amounts=amounts,
                first_month=first_month,
                purchase_date=data.purchase_date,
                annual_rate=data.annual_rate,
                method=method,
            )
            _, plan.monthly_applied = adjust_debt(
                self._debts,
                data.user_id,
                data.debt_id,
                total_delta=plan.total_to_pay,
                monthly_delta=plan.monthly_share,
            )
            self._repository.add(plan)
            self._uow.commit()
        return plan
