"""Endpoints de deudas no revolventes: préstamos personales, automotrices, hipotecas y otras."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from app.modules.liabilities.application.dtos import ListDebtsQuery
from app.modules.liabilities.application.services import LOAN_KINDS
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.presentation.common import (
    CurrentUser,
    page_response,
    register_shared_routes,
    scoped_debt_loader,
)
from app.modules.liabilities.presentation.dependencies import (
    GetAmortizationDep,
    GetDebtsSummaryDep,
    ListDebtsDep,
)
from app.modules.liabilities.presentation.schemas import (
    AmortizationResponse,
    DebtPageResponse,
    DebtsSummaryResponse,
    LoanCreateRequest,
    LoanKindInput,
)

router = APIRouter(prefix="/debts", tags=["Deudas"])
ScopedLoan = Annotated[DebtData, Depends(scoped_debt_loader(LOAN_KINDS, "debt_id"))]


@router.get("", status_code=status.HTTP_200_OK)
def list_debts(
    use_case: ListDebtsDep,
    user: CurrentUser,
    kind: LoanKindInput | None = None,
    status_filter: Annotated[
        Literal["active", "settled", "archived"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPageResponse:
    kinds = frozenset({kind}) if kind else LOAN_KINDS
    query = ListDebtsQuery(kinds, status_filter, limit, offset)
    return page_response(use_case.execute(user.id, query))


# Va antes de register_shared_routes: si no, "summary" se toma como {debt_id}.
@router.get("/summary", status_code=status.HTTP_200_OK)
def debts_summary(use_case: GetDebtsSummaryDep, user: CurrentUser) -> DebtsSummaryResponse:
    """Resumen de tarjetas y préstamos activos (incluye tarjetas aunque viva en /debts)."""
    return DebtsSummaryResponse.model_validate(use_case.execute(user.id))


register_shared_routes(router, LOAN_KINDS, LoanCreateRequest, "debt_id")


# debt_id lo consume ScopedLoan.
@router.get("/{debt_id}/amortization", status_code=status.HTTP_200_OK)  # noqa: FAST003
def amortization(loan: ScopedLoan, use_case: GetAmortizationDep) -> AmortizationResponse:
    return AmortizationResponse.model_validate(use_case.execute(loan))
