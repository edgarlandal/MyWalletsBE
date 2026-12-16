"""Piezas compartidas por los routers de tarjetas y de deudas."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status
from pydantic import BaseModel

from app.modules.identity.public_api import CurrentUserDep
from app.modules.liabilities.application.dtos import (
    DebtDetailOutput,
    DebtPageOutput,
    StatementInput,
)
from app.modules.liabilities.domain.debt import DebtKind
from app.modules.liabilities.domain.entities import CycleData, DebtData, PaymentData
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
    CreditBalanceApply,
    DebtPage,
    DebtResponse,
    DebtUpdate,
    PaymentCreate,
    PaymentResponse,
    PaymentUpdate,
    ReminderSettingsInput,
    StatementCapture,
    VoidPaymentRequest,
)

CurrentUser = CurrentUserDep
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]


@dataclass(frozen=True, slots=True)
class DebtScope:
    """Conjunto de tipos de deuda que atiende un grupo de endpoints."""

    kinds: frozenset[str]


CARD_SCOPE = DebtScope(frozenset({DebtKind.CREDIT_CARD.value}))
LOAN_SCOPE = DebtScope(
    frozenset(kind.value for kind in DebtKind if kind is not DebtKind.CREDIT_CARD)
)


def scoped_debt_loader(scope: DebtScope, id_name: str) -> Callable[..., DebtData]:
    """Dependencia que carga la deuda del path y responde 404 si es del otro grupo."""

    # El parámetro se llama debt_id en Python pero se expone como card_id/debt_id.
    def load(
        debt_id: Annotated[UUID, Path(alias=id_name)], user: CurrentUser, use_case: GetDebtDep
    ) -> DebtData:
        return use_case.execute(user.id, debt_id, scope.kinds)

    return load


def cycle_response(cycle: CycleData | None) -> dict[str, object] | None:
    if cycle is None:
        return None
    return {
        "id": cycle.id,
        "statement_date": cycle.statement_date,
        "due_date": cycle.due_date,
        "statement_balance": cycle.statement_balance,
        "minimum_payment": cycle.minimum_payment,
        "no_interest_payment": cycle.no_interest_payment,
        "total_paid": cycle.total_paid,
        "remaining_no_interest": cycle.remaining_no_interest,
        "overpaid_amount": cycle.overpaid_amount,
        "status": cycle.status,
    }


def debt_response(detail: DebtDetailOutput) -> dict[str, object]:
    debt = detail.debt
    return {
        "id": debt.id,
        "name": debt.name,
        "kind": debt.kind,
        "revolving": debt.revolving,
        "issuer": {"id": "custom", "name": debt.issuer_name} if debt.issuer_name else None,
        "last_four_digits": debt.last_four_digits,
        "currency": debt.currency,
        "credit_limit": debt.credit_limit,
        "original_amount": debt.original_amount,
        "current_balance": debt.current_balance,
        "monthly_payment": debt.monthly_payment,
        "available_credit": debt.available_credit,
        "credit_utilization": debt.credit_utilization,
        "credit_balance": debt.credit_balance,
        "statement_day": debt.statement_day,
        "due_day": debt.due_day,
        "next_statement_date": detail.next_statement_date,
        "next_due_date": detail.next_due_date,
        "days_until_statement": detail.days_until_statement,
        "days_until_due": detail.days_until_due,
        "current_cycle": cycle_response(detail.cycle),
        "status": debt.status,
        "notes": debt.notes,
        "balance_origin": "manual",
        "last_manually_updated_at": debt.last_manually_updated_at,
        "created_at": debt.created_at,
        "updated_at": debt.updated_at,
        "version": debt.version,
    }


def payment_response(payment: PaymentData) -> dict[str, object]:
    return {
        "id": payment.id,
        "debt_id": payment.debt_id,
        "cycle_id": payment.cycle_id,
        "amount": payment.amount,
        "paid_on": payment.paid_on,
        "source_account_id": payment.source_account_id,
        "installment_plan_id": payment.installment_plan_id,
        "kind": payment.kind,
        "status": payment.status,
        "overpayment_amount": payment.overpayment_amount,
        "note": payment.note,
        "created_at": payment.created_at,
    }


def page_response(page: DebtPageOutput) -> DebtPage:
    items = [debt_response(item) for item in page.items]
    return DebtPage(items=items, next_cursor=page.next_cursor, total=page.total)


def register_shared_routes(
    router: APIRouter, scope: DebtScope, create_schema: type[BaseModel], id_name: str
) -> None:
    """Registra en `router` los endpoints comunes a tarjetas y deudas.

    `id_name` es el nombre del parámetro de ruta (p. ej. ``card_id`` o ``debt_id``).
    """
    item = "{" + id_name + "}"
    ScopedDebt = Annotated[DebtData, Depends(scoped_debt_loader(scope, id_name))]  # noqa: N806

    @router.post("", status_code=status.HTTP_201_CREATED, response_model=DebtResponse)
    def create(
        payload: create_schema,  # type: ignore[valid-type]  # schema dinámico por grupo
        use_case: CreateDebtDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> dict[str, object]:
        values = cast(BaseModel, payload).model_dump(exclude_unset=False)
        return debt_response(use_case.execute(user.id, values, idempotency_key))

    @router.get(f"/{item}", response_model=DebtResponse)
    def get(debt: ScopedDebt, use_case: GetDebtDetailDep, user: CurrentUser) -> dict[str, object]:
        return debt_response(use_case.execute(user.id, debt))

    @router.patch(f"/{item}", response_model=DebtResponse)
    def update(
        debt: ScopedDebt, payload: DebtUpdate, use_case: UpdateDebtDep, user: CurrentUser
    ) -> dict[str, object]:
        values = payload.model_dump(exclude_unset=True)
        return debt_response(use_case.execute(user.id, debt.id, values))

    @router.post(f"/{item}/archive", status_code=status.HTTP_204_NO_CONTENT)
    def archive(debt: ScopedDebt, use_case: ArchiveDebtDep, user: CurrentUser) -> Response:
        use_case.execute(user.id, debt.id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.get(f"/{item}/cycles")
    def list_cycles(
        debt: ScopedDebt, use_case: ListCyclesDep, user: CurrentUser
    ) -> dict[str, object]:
        return {"items": [cycle_response(c) for c in use_case.execute(user.id, debt.id)]}

    @router.get(f"/{item}/cycles/current")
    def current_cycle(
        debt: ScopedDebt, use_case: GetCurrentCycleDep, user: CurrentUser
    ) -> dict[str, object] | None:
        return cycle_response(use_case.execute(user.id, debt.id))

    @router.post(
        f"/{item}/payments", status_code=status.HTTP_201_CREATED, response_model=PaymentResponse
    )
    def register_payment(
        debt: ScopedDebt,
        payload: PaymentCreate,
        use_case: RegisterPaymentDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
        cycle_id: Annotated[UUID | None, Query()] = None,
    ) -> dict[str, object]:
        result = use_case.execute(user.id, debt.id, cycle_id, payload.model_dump(), idempotency_key)
        return payment_response(result)

    @router.get(f"/{item}/payments")
    def list_payments(
        debt: ScopedDebt, use_case: ListPaymentsDep, user: CurrentUser, cycle_id: UUID | None = None
    ) -> dict[str, object]:
        results = use_case.execute(user.id, debt.id, cycle_id)
        return {"items": [payment_response(p) for p in results]}

    @router.patch(f"/{item}/payments/{{payment_id}}", response_model=PaymentResponse)
    def update_payment(
        debt: ScopedDebt,
        payment_id: UUID,
        payload: PaymentUpdate,
        use_case: UpdatePaymentDep,
        user: CurrentUser,
    ) -> dict[str, object]:
        values = payload.model_dump(exclude_unset=True)
        return payment_response(use_case.execute(user.id, debt.id, payment_id, values))

    @router.post(f"/{item}/payments/{{payment_id}}/void", status_code=status.HTTP_204_NO_CONTENT)
    def void_payment(
        debt: ScopedDebt,
        payment_id: UUID,
        payload: VoidPaymentRequest,
        use_case: VoidPaymentDep,
        user: CurrentUser,
    ) -> Response:
        use_case.execute(user.id, debt.id, payment_id, payload.reason)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post(f"/{item}/credit-balance/apply")
    def apply_credit_balance(
        debt: ScopedDebt,
        payload: CreditBalanceApply,
        cycle_id: UUID,
        use_case: ApplyCreditBalanceDep,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> dict[str, object]:
        result = use_case.execute(user.id, debt.id, cycle_id, payload.amount, idempotency_key)
        return cycle_response(result) or {}

    @router.get(f"/{item}/payment-calendar")
    def payment_calendar(
        debt: ScopedDebt, use_case: GetDebtDetailDep, user: CurrentUser
    ) -> dict[str, object]:
        detail = use_case.execute(user.id, debt)
        return {
            "statement_date": detail.next_statement_date,
            "due_date": detail.next_due_date,
            "days_until_statement": detail.days_until_statement,
            "days_until_due": detail.days_until_due,
        }

    @router.get(f"/{item}/reminder-settings")
    def get_reminder_settings(
        debt: ScopedDebt, use_case: GetReminderSettingsDep, user: CurrentUser
    ) -> dict[str, object]:
        return use_case.execute(user.id, debt.id)

    @router.put(f"/{item}/reminder-settings")
    def update_reminder_settings(
        debt: ScopedDebt,
        payload: ReminderSettingsInput,
        use_case: SaveReminderSettingsDep,
        user: CurrentUser,
    ) -> dict[str, object]:
        return use_case.execute(user.id, debt.id, payload.model_dump())


def statement_input(payload: StatementCapture) -> StatementInput:
    return StatementInput(
        payload.statement_balance, payload.minimum_payment, payload.no_interest_payment
    )
