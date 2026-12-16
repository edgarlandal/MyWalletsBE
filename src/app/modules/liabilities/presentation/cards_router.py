"""Endpoints de tarjetas de crédito (deudas revolventes con corte y pago)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query

from app.modules.liabilities.presentation.common import (
    CARD_SCOPE,
    CurrentUser,
    UseCases,
    cycle_response,
    liability_errors,
    list_page,
    load_scoped,
    register_shared_routes,
)
from app.modules.liabilities.presentation.schemas import (
    CardCreate,
    DebtPage,
    InstallmentPlanCreate,
    StatementCapture,
)

router = APIRouter(prefix="/cards", tags=["Tarjetas de crédito"])
CardId = Annotated[UUID, Path(alias="card_id")]


@router.get("")
def list_cards(
    service: UseCases,
    user: CurrentUser,
    status: Literal["active", "settled", "archived"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPage:
    with liability_errors():
        return list_page(service, user.id, CARD_SCOPE.kinds, status, limit, offset)


register_shared_routes(router, CARD_SCOPE, CardCreate, "card_id")


@router.put("/{card_id}/cycles/{cycle_id}/statement")
def set_statement(
    debt_id: CardId,
    cycle_id: UUID,
    payload: StatementCapture,
    service: UseCases,
    user: CurrentUser,
) -> dict[str, object]:
    with liability_errors():
        load_scoped(service, user.id, debt_id, CARD_SCOPE)
        result = service.set_statement(
            user.id,
            debt_id,
            cycle_id,
            payload.statement_balance,
            payload.minimum_payment,
            payload.no_interest_payment,
        )
        return cycle_response(result) or {}


@router.get("/{card_id}/installment-plans")
def list_installment_plans(
    debt_id: CardId, service: UseCases, user: CurrentUser
) -> dict[str, object]:
    with liability_errors():
        load_scoped(service, user.id, debt_id, CARD_SCOPE)
        return {"items": service.installment_plans(user.id, debt_id)}


@router.post("/{card_id}/installment-plans", status_code=201)
def create_installment_plan(
    debt_id: CardId, payload: InstallmentPlanCreate, service: UseCases, user: CurrentUser
) -> dict[str, object]:
    with liability_errors():
        load_scoped(service, user.id, debt_id, CARD_SCOPE)
        return service.create_installment_plan(user.id, debt_id, payload.model_dump())
