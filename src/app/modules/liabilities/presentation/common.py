"""Piezas compartidas por los routers de tarjetas y de deudas."""

from collections.abc import Callable, Collection
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status
from pydantic import BaseModel

from app.modules.auth.public_api import CurrentUserDep
from app.modules.liabilities.application.dtos import (
    DebtDetailOutput,
    DebtPageOutput,
    StatementInput,
)
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.presentation.dependencies import (
    ApplyCreditBalanceDep,
    ArchiveDebtDep,
    CreateDebtDep,
    GetCurrentCycleDep,
    GetDebtDep,
    GetDebtDetailDep,
    GetReminderSettingsDep,
    ListCyclesDep,
    ListPaymentsDep,
    RegisterPaymentDep,
    SaveReminderSettingsDep,
    UpdateDebtDep,
    UpdatePaymentDep,
    VoidPaymentDep,
)
from app.modules.liabilities.presentation.schemas import (
    CreditBalanceApplyRequest,
    CycleListResponse,
    CycleResponse,
    DebtPageResponse,
    DebtResponse,
    DebtUpdateRequest,
    IssuerResponse,
    PaymentCalendarResponse,
    PaymentCreateRequest,
    PaymentListResponse,
    PaymentResponse,
    PaymentUpdateRequest,
    PaymentVoidRequest,
    ReminderSettingsResponse,
    ReminderSettingsUpdateRequest,
    StatementCaptureRequest,
)

CurrentUser = CurrentUserDep
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]
CUSTOM_ISSUER_ID = "custom"
# Campos que DebtResponse copia tal cual de la deuda; el resto sale del detalle calculado.
DEBT_FIELDS = (
    "id",
    "name",
    "kind",
    "revolving",
    "last_four_digits",
    "currency",
    "credit_limit",
    "original_amount",
    "current_balance",
    "monthly_payment",
    "available_credit",
    "credit_utilization",
    "credit_balance",
    "statement_day",
    "due_day",
    "timezone",
    "ordinary_rate",
    "ordinary_rate_unit",
    "ordinary_rate_type",
    "ordinary_rate_valid_from",
    "late_rate",
    "late_rate_unit",
    "late_rate_type",
    "late_rate_valid_from",
    "cat",
    "term_months",
    "amortization_method",
    "payments_made",
    "start_date",
    "status",
    "notes",
    "last_manually_updated_at",
    "created_at",
    "updated_at",
    "version",
)


def scoped_debt_loader(kinds: Collection[str], id_name: str) -> Callable[..., DebtData]:
    """Dependencia que carga la deuda del path y responde 404 si es del otro grupo."""

    # El parámetro se llama debt_id en Python pero se expone como card_id/debt_id.
    def load(
        debt_id: Annotated[UUID, Path(alias=id_name)], user: CurrentUser, use_case: GetDebtDep
    ) -> DebtData:
        return use_case.execute(user.id, debt_id, kinds)

    return load


def debt_response(detail: DebtDetailOutput) -> DebtResponse:
    debt = detail.debt
    issuer = (
        IssuerResponse(id=CUSTOM_ISSUER_ID, name=debt.issuer_name) if debt.issuer_name else None
    )
    return DebtResponse(
        **{name: getattr(debt, name) for name in DEBT_FIELDS},
        issuer=issuer,
        next_statement_date=detail.next_statement_date,
        next_due_date=detail.next_due_date,
        days_until_statement=detail.days_until_statement,
        days_until_due=detail.days_until_due,
        current_cycle=CycleResponse.model_validate(detail.cycle) if detail.cycle else None,
        overdue=detail.overdue,
        overdue_cycles=[CycleResponse.model_validate(c) for c in detail.overdue_cycles],
    )


def page_response(page: DebtPageOutput) -> DebtPageResponse:
    items = [debt_response(item) for item in page.items]
    return DebtPageResponse(items=items, next_cursor=page.next_cursor, total=page.total)


def register_shared_routes(
    router: APIRouter, kinds: Collection[str], create_schema: type[BaseModel], id_name: str
) -> None:
    """Registra en `router` los endpoints comunes a tarjetas y deudas.

    `id_name` es el nombre del parámetro de ruta (p. ej. ``card_id`` o ``debt_id``).
    """
    item = "{" + id_name + "}"
    ScopedDebt = Annotated[DebtData, Depends(scoped_debt_loader(kinds, id_name))]  # noqa: N806

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create(
        payload: create_schema,  # type: ignore[valid-type]  # schema dinámico por grupo
        use_case: CreateDebtDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> DebtResponse:
        values = cast(BaseModel, payload).model_dump(exclude_unset=False)
        return debt_response(use_case.execute(user.id, values, idempotency_key))

    @router.get(f"/{item}", status_code=status.HTTP_200_OK)
    def get(debt: ScopedDebt, use_case: GetDebtDetailDep, user: CurrentUser) -> DebtResponse:
        return debt_response(use_case.execute(user.id, debt))

    @router.patch(f"/{item}", status_code=status.HTTP_200_OK)
    def update(
        debt: ScopedDebt, payload: DebtUpdateRequest, use_case: UpdateDebtDep, user: CurrentUser
    ) -> DebtResponse:
        values = payload.model_dump(exclude_unset=True)
        return debt_response(use_case.execute(user.id, debt.id, values))

    @router.post(f"/{item}/archive", status_code=status.HTTP_204_NO_CONTENT)
    def archive(debt: ScopedDebt, use_case: ArchiveDebtDep, user: CurrentUser) -> Response:
        use_case.execute(user.id, debt.id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.get(f"/{item}/cycles", status_code=status.HTTP_200_OK)
    def list_cycles(
        debt: ScopedDebt, use_case: ListCyclesDep, user: CurrentUser
    ) -> CycleListResponse:
        cycles = use_case.execute(user.id, debt.id)
        return CycleListResponse(items=[CycleResponse.model_validate(c) for c in cycles])

    @router.get(f"/{item}/cycles/current", status_code=status.HTTP_200_OK)
    def current_cycle(
        debt: ScopedDebt, use_case: GetCurrentCycleDep, user: CurrentUser
    ) -> CycleResponse | None:
        cycle = use_case.execute(user.id, debt.id)
        return CycleResponse.model_validate(cycle) if cycle else None

    @router.post(f"/{item}/payments", status_code=status.HTTP_201_CREATED)
    def register_payment(
        debt: ScopedDebt,
        payload: PaymentCreateRequest,
        use_case: RegisterPaymentDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
        cycle_id: Annotated[UUID | None, Query()] = None,
    ) -> PaymentResponse:
        result = use_case.execute(user.id, debt.id, cycle_id, payload.model_dump(), idempotency_key)
        return PaymentResponse.model_validate(result)

    @router.get(f"/{item}/payments", status_code=status.HTTP_200_OK)
    def list_payments(
        debt: ScopedDebt, use_case: ListPaymentsDep, user: CurrentUser, cycle_id: UUID | None = None
    ) -> PaymentListResponse:
        results = use_case.execute(user.id, debt.id, cycle_id)
        return PaymentListResponse(items=[PaymentResponse.model_validate(p) for p in results])

    @router.patch(f"/{item}/payments/{{payment_id}}", status_code=status.HTTP_200_OK)
    def update_payment(
        debt: ScopedDebt,
        payment_id: UUID,
        payload: PaymentUpdateRequest,
        use_case: UpdatePaymentDep,
        user: CurrentUser,
    ) -> PaymentResponse:
        values = payload.model_dump(exclude_unset=True)
        result = use_case.execute(user.id, debt.id, payment_id, values)
        return PaymentResponse.model_validate(result)

    @router.post(f"/{item}/payments/{{payment_id}}/void", status_code=status.HTTP_204_NO_CONTENT)
    def void_payment(
        debt: ScopedDebt,
        payment_id: UUID,
        payload: PaymentVoidRequest,
        use_case: VoidPaymentDep,
        user: CurrentUser,
    ) -> Response:
        use_case.execute(user.id, debt.id, payment_id, payload.reason)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post(f"/{item}/credit-balance/apply", status_code=status.HTTP_200_OK)
    def apply_credit_balance(
        debt: ScopedDebt,
        payload: CreditBalanceApplyRequest,
        cycle_id: UUID,
        use_case: ApplyCreditBalanceDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> CycleResponse:
        result = use_case.execute(user.id, debt.id, cycle_id, payload.amount, idempotency_key)
        return CycleResponse.model_validate(result)

    @router.get(f"/{item}/payment-calendar", status_code=status.HTTP_200_OK)
    def payment_calendar(
        debt: ScopedDebt, use_case: GetDebtDetailDep, user: CurrentUser
    ) -> PaymentCalendarResponse:
        detail = use_case.execute(user.id, debt)
        return PaymentCalendarResponse(
            statement_date=detail.next_statement_date,
            due_date=detail.next_due_date,
            days_until_statement=detail.days_until_statement,
            days_until_due=detail.days_until_due,
        )

    @router.get(f"/{item}/reminder-settings", status_code=status.HTTP_200_OK)
    def get_reminder_settings(
        debt: ScopedDebt, use_case: GetReminderSettingsDep, user: CurrentUser
    ) -> ReminderSettingsResponse:
        return ReminderSettingsResponse.model_validate(use_case.execute(user.id, debt.id))

    @router.put(f"/{item}/reminder-settings", status_code=status.HTTP_200_OK)
    def update_reminder_settings(
        debt: ScopedDebt,
        payload: ReminderSettingsUpdateRequest,
        use_case: SaveReminderSettingsDep,
        user: CurrentUser,
    ) -> ReminderSettingsResponse:
        result = use_case.execute(user.id, debt.id, payload.model_dump())
        return ReminderSettingsResponse.model_validate(result)


def statement_input(payload: StatementCaptureRequest) -> StatementInput:
    return StatementInput(
        payload.statement_balance, payload.minimum_payment, payload.no_interest_payment
    )
