from app.modules.monthly_payments.domain.entities import (
    Installment,
    InstallmentStatus,
    Plan,
    PlanStatus,
)
from app.modules.monthly_payments.domain.schedule import ChargeType, InterestMethod, PlanKind
from app.modules.monthly_payments.infrastructure.models import (
    MonthlyPaymentInstallmentModel,
    MonthlyPaymentPlanModel,
)


def installment_to_entity(model: MonthlyPaymentInstallmentModel) -> Installment:
    return Installment(
        id=model.id,
        number=model.number,
        month=model.month,
        amount=model.amount,
        paid_amount=model.paid_amount,
        overpaid_amount=model.overpaid_amount,
        status=InstallmentStatus(model.status),
        paid_on=model.paid_on,
        source_account_id=model.source_account_id,
        debt_applied=model.debt_applied,
        monthly_applied=model.monthly_applied,
    )


def plan_to_entity(model: MonthlyPaymentPlanModel) -> Plan:
    return Plan(
        id=model.id,
        user_id=model.user_id,
        debt_id=model.debt_id,
        kind=PlanKind(model.kind),
        description=model.description,
        principal=model.principal,
        charge=model.charge,
        term_months=model.term_months,
        monthly_share=model.monthly_share,
        installments=[installment_to_entity(item) for item in model.installments],
        purchase_date=model.purchase_date,
        annual_rate=model.annual_rate,
        method=InterestMethod(model.method) if model.method else None,
        charge_type=ChargeType(model.charge_type) if model.charge_type else None,
        charge_value=model.charge_value,
        status=PlanStatus(model.status),
        monthly_applied=model.monthly_applied,
    )


def copy_installment(source: Installment, target: MonthlyPaymentInstallmentModel) -> None:
    target.number = source.number
    target.month = source.month
    target.amount = source.amount
    target.paid_amount = source.paid_amount
    target.overpaid_amount = source.overpaid_amount
    target.status = source.status.value
    target.paid_on = source.paid_on
    target.source_account_id = source.source_account_id
    target.debt_applied = source.debt_applied
    target.monthly_applied = source.monthly_applied


def plan_to_model(plan: Plan) -> MonthlyPaymentPlanModel:
    model = MonthlyPaymentPlanModel(
        id=plan.id,
        user_id=plan.user_id,
        debt_id=plan.debt_id,
        kind=plan.kind.value,
        description=plan.description,
        principal=plan.principal,
        charge=plan.charge,
        term_months=plan.term_months,
        monthly_share=plan.monthly_share,
        purchase_date=plan.purchase_date,
        annual_rate=plan.annual_rate,
        method=plan.method.value if plan.method else None,
        charge_type=plan.charge_type.value if plan.charge_type else None,
        charge_value=plan.charge_value,
        status=plan.status.value,
        monthly_applied=plan.monthly_applied,
    )
    for item in plan.installments:
        row = MonthlyPaymentInstallmentModel(id=item.id, plan_id=plan.id, user_id=plan.user_id)
        copy_installment(item, row)
        model.installments.append(row)
    return model
