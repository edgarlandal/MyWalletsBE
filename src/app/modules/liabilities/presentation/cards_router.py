"""Endpoints de tarjetas de crédito (deudas revolventes con corte y pago)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.modules.liabilities.application.dtos import ListDebtsQuery
from app.modules.liabilities.application.services import CARD_KINDS
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.presentation.common import (
    CurrentUser,
    page_response,
    register_shared_routes,
    scoped_debt_loader,
    statement_input,
)
from app.modules.liabilities.presentation.dependencies import ListDebtsDep, SetStatementDep
from app.modules.liabilities.presentation.schemas import (
    CardCreateRequest,
    CycleResponse,
    DebtPageResponse,
    StatementCaptureRequest,
)

router = APIRouter(prefix="/cards", tags=["Tarjetas de crédito"])
ScopedCard = Annotated[DebtData, Depends(scoped_debt_loader(CARD_KINDS, "card_id"))]


@router.get("", status_code=status.HTTP_200_OK)
def list_cards(
    use_case: ListDebtsDep,
    user: CurrentUser,
    status_filter: Annotated[
        Literal["active", "settled", "archived"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPageResponse:
    query = ListDebtsQuery(CARD_KINDS, status_filter, limit, offset)
    return page_response(use_case.execute(user.id, query))


register_shared_routes(router, CARD_KINDS, CardCreateRequest, "card_id")


# card_id lo consume ScopedCard.
@router.put("/{card_id}/cycles/{cycle_id}/statement", status_code=status.HTTP_200_OK)  # noqa: FAST003
def set_statement(
    card: ScopedCard,
    cycle_id: UUID,
    payload: StatementCaptureRequest,
    use_case: SetStatementDep,
    user: CurrentUser,
) -> CycleResponse:
    result = use_case.execute(user.id, card.id, cycle_id, statement_input(payload))
    return CycleResponse.model_validate(result)
