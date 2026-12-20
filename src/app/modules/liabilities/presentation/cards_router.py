"""Endpoints de tarjetas de crédito (deudas revolventes con corte y pago)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.modules.liabilities.application.dtos import ListDebtsQuery
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.presentation.common import (
    CARD_SCOPE,
    CurrentUser,
    cycle_response,
    page_response,
    register_shared_routes,
    scoped_debt_loader,
    statement_input,
)
from app.modules.liabilities.presentation.dependencies import (
    ListDebtsDep,
    SetStatementDep,
)
from app.modules.liabilities.presentation.schemas import (
    CardCreate,
    DebtPage,
    StatementCapture,
)

router = APIRouter(prefix="/cards", tags=["Tarjetas de crédito"])
ScopedCard = Annotated[DebtData, Depends(scoped_debt_loader(CARD_SCOPE, "card_id"))]


@router.get("")
def list_cards(
    use_case: ListDebtsDep,
    user: CurrentUser,
    status: Literal["active", "settled", "archived"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPage:
    query = ListDebtsQuery(CARD_SCOPE.kinds, status, limit, offset)
    return page_response(use_case.execute(user.id, query))


register_shared_routes(router, CARD_SCOPE, CardCreate, "card_id")


@router.put("/{card_id}/cycles/{cycle_id}/statement")  # noqa: FAST003  # card_id va a ScopedCard
def set_statement(
    card: ScopedCard,
    cycle_id: UUID,
    payload: StatementCapture,
    use_case: SetStatementDep,
    user: CurrentUser,
) -> dict[str, object]:
    result = use_case.execute(user.id, card.id, cycle_id, statement_input(payload))
    return cycle_response(result) or {}
