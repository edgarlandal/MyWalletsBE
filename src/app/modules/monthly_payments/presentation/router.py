"""Endpoints de Pagos Mensuales: planes, renglones, pagos y vista por meses."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query, Response, status

from app.core.idempotency import IdempotencyDep
from app.modules.auth.public_api import CurrentUserDep
from app.modules.monthly_payments.application.dtos import (
    DeferralPlanInput,
    ManualPlanInput,
    MonthPaymentInput,
    PaymentInput,
    PurchasePlanInput,
)
from app.modules.monthly_payments.presentation.dependencies import (
    CancelPlanDep,
    CreateDeferralDep,
    CreateManualDep,
    CreatePurchaseDep,
    GetCalendarDep,
    GetPlanDep,
    ListPlansDep,
    PayInstallmentDep,
    PayMonthDep,
    UnpayInstallmentDep,
    UpdateInstallmentDep,
)
from app.modules.monthly_payments.presentation.schemas import (
    CalendarMonthResponse,
    DeferralPlanCreateRequest,
    InstallmentPaymentRequest,
    InstallmentUpdateRequest,
    ManualPlanCreateRequest,
    Month,
    MonthPaymentRequest,
    PlanResponse,
    PurchasePlanCreateRequest,
)

router = APIRouter(prefix="/monthly-payments", tags=["Pagos mensuales"])
PAYMENT_NOTE = (
    "Registra aquí las mensualidades; el pago de ciclo de Deudas es para abonos sueltos. "
    "Usar ambos para la misma mensualidad descuenta dos veces."
)


@router.post("/plans/manual", status_code=status.HTTP_201_CREATED)
def create_manual_plan(
    body: ManualPlanCreateRequest,
    user: CurrentUserDep,
    use_case: CreateManualDep,
    idempotency: IdempotencyDep,
) -> PlanResponse:
    rows = tuple((row.month, row.amount) for row in body.installments)
    data = ManualPlanInput(user.id, body.debt_id, body.description, rows)
    return idempotency.once(user.id, body, PlanResponse, lambda: use_case.execute(data))


@router.post("/plans/purchase", status_code=status.HTTP_201_CREATED)
def create_purchase_plan(
    body: PurchasePlanCreateRequest,
    user: CurrentUserDep,
    use_case: CreatePurchaseDep,
    idempotency: IdempotencyDep,
) -> PlanResponse:
    data = PurchasePlanInput(
        user_id=user.id,
        debt_id=body.debt_id,
        description=body.description,
        total=body.total,
        term_months=body.term_months,
        purchase_date=body.purchase_date,
        annual_rate=body.annual_rate,
        method=body.method,
        first_month=body.first_month,
    )
    return idempotency.once(user.id, body, PlanResponse, lambda: use_case.execute(data))


@router.post("/plans/deferral", status_code=status.HTTP_201_CREATED)
def create_deferral_plan(
    body: DeferralPlanCreateRequest,
    user: CurrentUserDep,
    use_case: CreateDeferralDep,
    idempotency: IdempotencyDep,
) -> PlanResponse:
    data = DeferralPlanInput(
        user_id=user.id,
        debt_id=body.debt_id,
        description=body.description,
        principal=body.principal,
        term_months=body.term_months,
        charge_type=body.charge_type,
        charge_value=body.charge_value,
        first_month=body.first_month,
    )
    return idempotency.once(user.id, body, PlanResponse, lambda: use_case.execute(data))


@router.get("/plans", status_code=status.HTTP_200_OK)
def list_plans(
    user: CurrentUserDep,
    use_case: ListPlansDep,
    debt_id: UUID | None = None,
    status_filter: Annotated[
        Literal["active", "completed", "cancelled"] | None, Query(alias="status")
    ] = None,
) -> list[PlanResponse]:
    return [
        PlanResponse.model_validate(p) for p in use_case.execute(user.id, debt_id, status_filter)
    ]


@router.get("/plans/{plan_id}", status_code=status.HTTP_200_OK)
def get_plan(plan_id: UUID, user: CurrentUserDep, use_case: GetPlanDep) -> PlanResponse:
    return PlanResponse.model_validate(use_case.execute(user.id, plan_id))


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_plan(plan_id: UUID, user: CurrentUserDep, use_case: CancelPlanDep) -> Response:
    use_case.execute(user.id, plan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/installments/{installment_id}", status_code=status.HTTP_200_OK)
def update_installment(
    installment_id: UUID,
    body: InstallmentUpdateRequest,
    user: CurrentUserDep,
    use_case: UpdateInstallmentDep,
) -> PlanResponse:
    return PlanResponse.model_validate(
        use_case.execute(user.id, installment_id, body.amount, body.month)
    )


@router.post(
    "/installments/{installment_id}/payment",
    status_code=status.HTTP_200_OK,
    description=PAYMENT_NOTE,
)
def pay_installment(
    installment_id: UUID,
    body: InstallmentPaymentRequest,
    user: CurrentUserDep,
    use_case: PayInstallmentDep,
) -> PlanResponse:
    data = PaymentInput(user.id, installment_id, body.paid_on, body.amount, body.source_account_id)
    return PlanResponse.model_validate(use_case.execute(data))


@router.delete("/installments/{installment_id}/payment", status_code=status.HTTP_204_NO_CONTENT)
def unpay_installment(
    installment_id: UUID, user: CurrentUserDep, use_case: UnpayInstallmentDep
) -> Response:
    use_case.execute(user.id, installment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/debts/{debt_id}/months/{month}/payment",
    status_code=status.HTTP_200_OK,
    description=PAYMENT_NOTE,
)
def pay_month(
    debt_id: UUID,
    month: Annotated[Month, Path()],
    body: MonthPaymentRequest,
    user: CurrentUserDep,
    use_case: PayMonthDep,
) -> list[PlanResponse]:
    data = MonthPaymentInput(user.id, debt_id, month, body.paid_on, body.source_account_id)
    return [PlanResponse.model_validate(plan) for plan in use_case.execute(data)]


@router.get("/calendar", status_code=status.HTTP_200_OK)
def calendar(
    user: CurrentUserDep,
    use_case: GetCalendarDep,
    start: Annotated[Month, Query(alias="from")],
    end: Annotated[Month, Query(alias="to")],
    debt_id: UUID | None = None,
) -> list[CalendarMonthResponse]:
    months = use_case.execute(user.id, start, end, debt_id)
    return [CalendarMonthResponse.model_validate(month) for month in months]
