import secrets
from datetime import date
from decimal import Decimal
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.modules.identity.models import User
from app.modules.identity.router import current_user
from app.modules.liabilities.application.dto import CycleData, DebtData, PaymentData
from app.modules.liabilities.application.use_cases import LiabilityUseCases
from app.modules.liabilities.domain.amortization import calculate_amortization
from app.modules.liabilities.domain.calendar import next_statement_date
from app.modules.liabilities.domain.errors import (
    LiabilityConflict,
    LiabilityNotFound,
    LiabilityValidationError,
)
from app.modules.liabilities.infrastructure.clock import SystemClock
from app.modules.liabilities.infrastructure.persistence.models import DebtRecord
from app.modules.liabilities.infrastructure.persistence.repositories import (
    SqlAlchemyLiabilityRepository,
)
from app.modules.liabilities.presentation.schemas import (
    CreditBalanceApply,
    DebtCreate,
    DebtPage,
    DebtResponse,
    DebtUpdate,
    InstallmentPlanCreate,
    NotificationRead,
    NotificationSnooze,
    PaymentCreate,
    PaymentResponse,
    PaymentUpdate,
    ReminderSettingsInput,
    StatementCapture,
    VoidPaymentRequest,
)

router = APIRouter(prefix="/debts", tags=["Deudas y tarjetas"])
notification_router = APIRouter(prefix="/notifications", tags=["Notificaciones"])
internal_router = APIRouter(prefix="/internal/notifications", tags=["Operación interna"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(current_user)]


def use_cases(db: DbSession) -> LiabilityUseCases:
    return LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())


def translate_errors(error: Exception) -> NoReturn:
    if isinstance(error, LiabilityNotFound):
        raise HTTPException(404, "Recurso no encontrado") from error
    if isinstance(error, LiabilityConflict):
        raise HTTPException(409, str(error)) from error
    if isinstance(error, LiabilityValidationError):
        raise HTTPException(422, str(error)) from error
    raise error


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


@router.get("")
def list_debts(
    db: DbSession,
    user: CurrentUser,
    kind: str | None = None,
    status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPage:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        records, total = service.list_debts(user.id, kind, status, limit, offset)
        items = []
        for debt in records:
            cycle = service.current_cycle(user.id, debt.id)
            today = SystemClock().today(debt.timezone)
            items.append(debt_response(debt, cycle, today))
        next_cursor = str(offset + limit) if offset + limit < total else None
        return DebtPage(items=items, next_cursor=next_cursor, total=total)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("", status_code=201, response_model=DebtResponse)
def create_debt(
    payload: DebtCreate,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        debt = service.create_debt(
            user.id, payload.model_dump(exclude_unset=False), idempotency_key
        )
        cycle = service.current_cycle(user.id, debt.id)
        return debt_response(debt, cycle, SystemClock().today(debt.timezone))
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}", response_model=DebtResponse)
def get_debt(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        debt = service.get_debt(user.id, debt_id)
        return debt_response(
            debt, service.current_cycle(user.id, debt_id), SystemClock().today(debt.timezone)
        )
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.patch("/{debt_id}", response_model=DebtResponse)
def update_debt(
    debt_id: UUID, payload: DebtUpdate, db: DbSession, user: CurrentUser
) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        values = payload.model_dump(exclude_unset=True)
        debt = service.update_debt(user.id, debt_id, values)
        return debt_response(
            debt, service.current_cycle(user.id, debt_id), SystemClock().today(debt.timezone)
        )
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("/{debt_id}/archive", status_code=204)
def archive_debt(debt_id: UUID, db: DbSession, user: CurrentUser) -> Response:
    try:
        LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).archive_debt(
            user.id, debt_id
        )
        return Response(status_code=204)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/cycles")
def list_cycles(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        service.current_cycle(user.id, debt_id)
        return {"items": [cycle_response(item) for item in service.cycles(user.id, debt_id)]}
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/cycles/current")
def current_cycle(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object] | None:
    try:
        return cycle_response(
            LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).current_cycle(
                user.id, debt_id
            )
        )
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.put("/{debt_id}/cycles/{cycle_id}/statement")
def set_statement(
    debt_id: UUID, cycle_id: UUID, payload: StatementCapture, db: DbSession, user: CurrentUser
) -> dict[str, object]:
    try:
        result = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).set_statement(
            user.id,
            debt_id,
            cycle_id,
            payload.statement_balance,
            payload.minimum_payment,
            payload.no_interest_payment,
        )
        return cycle_response(result) or {}
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("/{debt_id}/payments", status_code=201, response_model=PaymentResponse)
def register_payment(
    debt_id: UUID,
    payload: PaymentCreate,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
    cycle_id: Annotated[UUID | None, Query()] = None,
) -> dict[str, object]:
    try:
        service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
        selected_cycle_id = cycle_id or service.current_cycle_id(user.id, debt_id)
        result = service.register_payment(
            user.id,
            debt_id,
            selected_cycle_id,
            payload.model_dump(),
            idempotency_key,
        )
        return payment_response(result)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/payments")
def list_payments(
    debt_id: UUID, db: DbSession, user: CurrentUser, cycle_id: UUID | None = None
) -> dict[str, object]:
    try:
        results = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).payments(
            user.id, debt_id, cycle_id
        )
        return {"items": [payment_response(item) for item in results]}
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.patch("/{debt_id}/payments/{payment_id}", response_model=PaymentResponse)
def update_payment(
    debt_id: UUID, payment_id: UUID, payload: PaymentUpdate, db: DbSession, user: CurrentUser
) -> dict[str, object]:
    try:
        item = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).update_payment(
            user.id,
            debt_id,
            payment_id,
            payload.model_dump(exclude_unset=True),
        )
        return payment_response(item)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("/{debt_id}/payments/{payment_id}/void", status_code=204)
def void_payment(
    debt_id: UUID, payment_id: UUID, payload: VoidPaymentRequest, db: DbSession, user: CurrentUser
) -> Response:
    try:
        LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).void_payment(
            user.id, debt_id, payment_id, payload.reason
        )
        return Response(status_code=204)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("/{debt_id}/credit-balance/apply")
def apply_credit_balance(
    debt_id: UUID,
    payload: CreditBalanceApply,
    cycle_id: UUID,
    db: DbSession,
    user: CurrentUser,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)],
) -> dict[str, object]:
    try:
        result = LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).apply_credit_balance(
            user.id,
            debt_id,
            cycle_id,
            payload.amount,
            idempotency_key,
        )
        return cycle_response(result) or {}
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/payment-calendar")
def payment_calendar(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        debt = service.get_debt(user.id, debt_id)
        cycle = service.current_cycle(user.id, debt_id)
        today = SystemClock().today(debt.timezone)
        statement = next_statement_date(today, debt.statement_day) if debt.statement_day else None
        due_date = cycle.due_date if cycle else debt.next_due_date
        return {
            "statement_date": statement,
            "due_date": due_date,
            "days_until_statement": (statement - today).days if statement else None,
            "days_until_due": (due_date - today).days if due_date else None,
        }
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/amortization")
def amortization(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    service = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock())
    try:
        debt = service.get_debt(user.id, debt_id)
        missing = []
        if debt.kind == "credit_card":
            return {
                "items": [],
                "missing": [
                    "la amortización de tarjetas no se infiere; solo se ofrece "
                    "una simulación con supuestos"
                ],
            }
        if debt.ordinary_rate_unit not in {"annual", "monthly"}:
            missing.append("ordinary_rate_unit (annual o monthly; daily requiere base de días)")
        if debt.ordinary_rate_type not in {"nominal", "effective"}:
            missing.append("ordinary_rate_type")
        if debt.ordinary_rate is None:
            missing.append("ordinary_rate")
        if debt.term_months is None:
            missing.append("term_months")
        if debt.amortization_method is None:
            missing.append("amortization_method")
        if debt.next_due_date is None:
            missing.append("next_due_date")
        if missing:
            return {"items": [], "missing": missing, "assumptions": []}
        assert debt.ordinary_rate is not None and debt.term_months is not None
        assert debt.next_due_date is not None and debt.amortization_method is not None
        monthly_rate = debt.ordinary_rate
        if debt.ordinary_rate_unit == "annual":
            monthly_rate = (
                (Decimal("1") + monthly_rate) ** (Decimal("1") / Decimal("12")) - Decimal("1")
                if debt.ordinary_rate_type == "effective"
                else monthly_rate / Decimal("12")
            )
        remaining_months = debt.term_months - debt.payments_made
        if remaining_months <= 0:
            return {
                "items": [],
                "missing": [],
                "assumptions": ["El plazo capturado ya fue cubierto."],
            }
        schedule, remaining = calculate_amortization(
            debt.current_balance,
            monthly_rate,
            remaining_months,
            debt.next_due_date,
            debt.amortization_method,
        )
        return {
            "items": [
                {
                    "number": item.number,
                    "due_date": item.due_date,
                    "payment": item.payment,
                    "principal": item.principal,
                    "interest": item.interest,
                    "remaining_balance": item.remaining_balance,
                }
                for item in schedule
            ],
            "missing": remaining,
            "assumptions": [
                f"Tasa mensual constante; método {debt.amortization_method}; "
                "redondeo HALF_UP a centavos."
            ],
        }
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/installment-plans")
def list_installment_plans(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    try:
        items = LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).installment_plans(user.id, debt_id)
        return {"items": items}
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.post("/{debt_id}/installment-plans", status_code=201)
def create_installment_plan(
    debt_id: UUID, payload: InstallmentPlanCreate, db: DbSession, user: CurrentUser
) -> dict[str, object]:
    try:
        return LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).create_installment_plan(
            user.id,
            debt_id,
            payload.model_dump(),
        )
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.get("/{debt_id}/reminder-settings")
def get_reminder_settings(debt_id: UUID, db: DbSession, user: CurrentUser) -> dict[str, object]:
    try:
        return LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).reminder_settings(user.id, debt_id)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@router.put("/{debt_id}/reminder-settings")
def update_reminder_settings(
    debt_id: UUID, payload: ReminderSettingsInput, db: DbSession, user: CurrentUser
) -> dict[str, object]:
    try:
        return LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).save_reminder_settings(
            user.id,
            debt_id,
            payload.model_dump(),
        )
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@notification_router.get("")
def list_notifications(db: DbSession, user: CurrentUser) -> dict[str, object]:
    items = LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).notifications(
        user.id
    )
    return {
        "items": [NotificationRead.model_validate(item, from_attributes=True) for item in items]
    }


@notification_router.post("/{notification_id}/read", status_code=204)
def mark_notification_read(notification_id: UUID, db: DbSession, user: CurrentUser) -> Response:
    try:
        LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).mark_notification_read(
            user.id, notification_id
        )
        return Response(status_code=204)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@notification_router.post("/{notification_id}/snooze", status_code=204)
def snooze_notification(
    notification_id: UUID, payload: NotificationSnooze, db: DbSession, user: CurrentUser
) -> Response:
    try:
        LiabilityUseCases(SqlAlchemyLiabilityRepository(db), SystemClock()).snooze_notification(
            user.id,
            notification_id,
            payload.snoozed_until,
        )
        return Response(status_code=204)
    except (LiabilityNotFound, LiabilityConflict, LiabilityValidationError) as error:
        translate_errors(error)


@internal_router.post("/generate")
def generate_notifications(
    db: DbSession,
    service_token: Annotated[str | None, Header(alias="X-Service-Token")] = None,
) -> dict[str, int]:
    expected = get_settings().internal_service_token
    if not expected:
        raise HTTPException(503, "La generación interna no está configurada")
    if service_token is None or not secrets.compare_digest(service_token, expected):
        raise HTTPException(401, "Credencial de servicio inválida")
    user_ids = db.scalars(select(DebtRecord.user_id).distinct()).all()
    generated = 0
    for user_id in user_ids:
        generated += LiabilityUseCases(
            SqlAlchemyLiabilityRepository(db), SystemClock()
        ).generate_notifications(user_id)
    return {"created": generated}
