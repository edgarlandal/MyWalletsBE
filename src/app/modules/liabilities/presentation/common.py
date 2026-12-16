"""Piezas compartidas por los routers de tarjetas y de deudas."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.modules.identity.models import User
from app.modules.identity.router import current_user
from app.modules.liabilities.application.dto import CycleData, DebtData, PaymentData
from app.modules.liabilities.application.use_cases import LiabilityUseCases
from app.modules.liabilities.domain.calendar import next_statement_date
from app.modules.liabilities.domain.debt import DebtKind
from app.modules.liabilities.domain.errors import (
    LiabilityConflict,
    LiabilityNotFound,
    LiabilityValidationError,
)
from app.modules.liabilities.infrastructure.clock import SystemClock
from app.modules.liabilities.infrastructure.persistence.repositories import (
    SqlAlchemyLiabilityRepository,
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
    VoidPaymentRequest,
)
from app.shared.infrastructure.database import get_db

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(current_user)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]


def build_use_cases(db: DbSession) -> LiabilityUseCases:
    return LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())


UseCases = Annotated[LiabilityUseCases, Depends(build_use_cases)]


@contextmanager
def liability_errors() -> Iterator[None]:
    """Traduce errores de dominio a respuestas HTTP."""
    try:
        yield
    except LiabilityNotFound as error:
        raise HTTPException(404, "Recurso no encontrado") from error
    except LiabilityConflict as error:
        raise HTTPException(409, str(error)) from error
    except LiabilityValidationError as error:
        raise HTTPException(422, str(error)) from error


@dataclass(frozen=True, slots=True)
class DebtScope:
    """Conjunto de tipos de deuda que atiende un grupo de endpoints."""

    kinds: frozenset[str]


CARD_SCOPE = DebtScope(frozenset({DebtKind.CREDIT_CARD.value}))
LOAN_SCOPE = DebtScope(
    frozenset(kind.value for kind in DebtKind if kind is not DebtKind.CREDIT_CARD)
)


def load_scoped(
    service: LiabilityUseCases, user_id: UUID, debt_id: UUID, scope: DebtScope
) -> DebtData:
    """Obtiene la deuda y responde 404 si pertenece al otro grupo de endpoints."""
    debt = service.get_debt(user_id, debt_id)
    if debt.kind not in scope.kinds:
        raise LiabilityNotFound
    return debt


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


def debt_response(debt: DebtData, cycle: CycleData | None, today: date) -> dict[str, object]:
    next_cut = next_statement_date(today, debt.statement_day) if debt.statement_day else None
    next_due = cycle.due_date if cycle else debt.next_due_date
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
        "next_statement_date": next_cut,
        "next_due_date": next_due,
        "days_until_statement": (next_cut - today).days if next_cut else None,
        "days_until_due": (next_due - today).days if next_due else None,
        "current_cycle": cycle_response(cycle),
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


def full_debt_response(
    service: LiabilityUseCases, user_id: UUID, debt: DebtData
) -> dict[str, object]:
    cycle = service.current_cycle(user_id, debt.id)
    return debt_response(debt, cycle, SystemClock().today(debt.timezone))


def list_page(
    service: LiabilityUseCases,
    user_id: UUID,
    kinds: frozenset[str],
    status: str | None,
    limit: int,
    offset: int,
) -> DebtPage:
    records, total = service.list_debts(user_id, kinds, status, limit, offset)
    items = [full_debt_response(service, user_id, debt) for debt in records]
    next_cursor = str(offset + limit) if offset + limit < total else None
    return DebtPage(items=items, next_cursor=next_cursor, total=total)


def register_shared_routes(
    router: APIRouter, scope: DebtScope, create_schema: type[BaseModel], id_name: str
) -> None:
    """Registra en `router` los endpoints comunes a tarjetas y deudas.

    `id_name` es el nombre del parámetro de ruta (p. ej. ``card_id`` o ``debt_id``).
    """
    item = "{" + id_name + "}"
    # El parámetro se llama debt_id en Python pero se expone como card_id/debt_id.
    ItemId = Annotated[UUID, Path(alias=id_name)]

    @router.post("", status_code=201, response_model=DebtResponse)
    def create(
        payload: create_schema,  # type: ignore[valid-type]
        service: UseCases,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> dict[str, object]:
        with liability_errors():
            values = cast(BaseModel, payload).model_dump(exclude_unset=False)
            debt = service.create_debt(user.id, values, idempotency_key)
            return full_debt_response(service, user.id, debt)

    @router.get(f"/{item}", response_model=DebtResponse)
    def get(debt_id: ItemId, service: UseCases, user: CurrentUser) -> dict[str, object]:
        with liability_errors():
            debt = load_scoped(service, user.id, debt_id, scope)
            return full_debt_response(service, user.id, debt)

    @router.patch(f"/{item}", response_model=DebtResponse)
    def update(
        debt_id: ItemId,
        payload: DebtUpdate,
        service: UseCases,
        user: CurrentUser,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            debt = service.update_debt(user.id, debt_id, payload.model_dump(exclude_unset=True))
            return full_debt_response(service, user.id, debt)

    @router.post(f"/{item}/archive", status_code=204)
    def archive(debt_id: ItemId, service: UseCases, user: CurrentUser) -> Response:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            service.archive_debt(user.id, debt_id)
            return Response(status_code=204)

    @router.get(f"/{item}/cycles")
    def list_cycles(debt_id: ItemId, service: UseCases, user: CurrentUser) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            return {"items": [cycle_response(c) for c in service.cycles(user.id, debt_id)]}

    @router.get(f"/{item}/cycles/current")
    def current_cycle(
        debt_id: ItemId, service: UseCases, user: CurrentUser
    ) -> dict[str, object] | None:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            return cycle_response(service.current_cycle(user.id, debt_id))

    @router.post(f"/{item}/payments", status_code=201, response_model=PaymentResponse)
    def register_payment(
        debt_id: ItemId,
        payload: PaymentCreate,
        service: UseCases,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
        cycle_id: Annotated[UUID | None, Query()] = None,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            selected_cycle_id = cycle_id or service.current_cycle_id(user.id, debt_id)
            result = service.register_payment(
                user.id, debt_id, selected_cycle_id, payload.model_dump(), idempotency_key
            )
            return payment_response(result)

    @router.get(f"/{item}/payments")
    def list_payments(
        debt_id: ItemId,
        service: UseCases,
        user: CurrentUser,
        cycle_id: UUID | None = None,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            results = service.payments(user.id, debt_id, cycle_id)
            return {"items": [payment_response(p) for p in results]}

    @router.patch(f"/{item}/payments/{{payment_id}}", response_model=PaymentResponse)
    def update_payment(
        debt_id: ItemId,
        payment_id: UUID,
        payload: PaymentUpdate,
        service: UseCases,
        user: CurrentUser,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            result = service.update_payment(
                user.id, debt_id, payment_id, payload.model_dump(exclude_unset=True)
            )
            return payment_response(result)

    @router.post(f"/{item}/payments/{{payment_id}}/void", status_code=204)
    def void_payment(
        debt_id: ItemId,
        payment_id: UUID,
        payload: VoidPaymentRequest,
        service: UseCases,
        user: CurrentUser,
    ) -> Response:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            service.void_payment(user.id, debt_id, payment_id, payload.reason)
            return Response(status_code=204)

    @router.post(f"/{item}/credit-balance/apply")
    def apply_credit_balance(
        debt_id: ItemId,
        payload: CreditBalanceApply,
        cycle_id: UUID,
        service: UseCases,
        user: CurrentUser,
        idempotency_key: IdempotencyKey,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            result = service.apply_credit_balance(
                user.id, debt_id, cycle_id, payload.amount, idempotency_key
            )
            return cycle_response(result) or {}

    @router.get(f"/{item}/payment-calendar")
    def payment_calendar(
        debt_id: ItemId, service: UseCases, user: CurrentUser
    ) -> dict[str, object]:
        with liability_errors():
            debt = load_scoped(service, user.id, debt_id, scope)
            cycle = service.current_cycle(user.id, debt_id)
            today = SystemClock().today(debt.timezone)
            statement = (
                next_statement_date(today, debt.statement_day) if debt.statement_day else None
            )
            due_date = cycle.due_date if cycle else debt.next_due_date
            return {
                "statement_date": statement,
                "due_date": due_date,
                "days_until_statement": (statement - today).days if statement else None,
                "days_until_due": (due_date - today).days if due_date else None,
            }

    @router.get(f"/{item}/reminder-settings")
    def get_reminder_settings(
        debt_id: ItemId, service: UseCases, user: CurrentUser
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            return service.reminder_settings(user.id, debt_id)

    @router.put(f"/{item}/reminder-settings")
    def update_reminder_settings(
        debt_id: ItemId,
        payload: ReminderSettingsInput,
        service: UseCases,
        user: CurrentUser,
    ) -> dict[str, object]:
        with liability_errors():
            load_scoped(service, user.id, debt_id, scope)
            return service.save_reminder_settings(user.id, debt_id, payload.model_dump())
