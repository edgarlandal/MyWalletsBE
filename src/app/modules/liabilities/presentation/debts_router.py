"""Endpoints de deudas no revolventes: préstamos personales, automotrices, hipotecas y otras."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.modules.liabilities.application.dtos import ListDebtsQuery
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.presentation.common import (
    LOAN_SCOPE,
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
    DebtPage,
    DebtsSummaryResponse,
    LoanCreate,
    LoanKindInput,
)

router = APIRouter(prefix="/debts", tags=["Deudas"])
ScopedLoan = Annotated[DebtData, Depends(scoped_debt_loader(LOAN_SCOPE, "debt_id"))]


@router.get("")
def list_debts(
    use_case: ListDebtsDep,
    user: CurrentUser,
    kind: LoanKindInput | None = None,
    status: Literal["active", "settled", "archived"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPage:
    kinds = frozenset({kind}) if kind else LOAN_SCOPE.kinds
    return page_response(use_case.execute(user.id, ListDebtsQuery(kinds, status, limit, offset)))


# Va antes de register_shared_routes: si no, "summary" se toma como {debt_id}.
@router.get("/summary")
def debts_summary(use_case: GetDebtsSummaryDep, user: CurrentUser) -> DebtsSummaryResponse:
    """Resumen de tarjetas y préstamos activos (incluye tarjetas aunque viva en /debts)."""
    return DebtsSummaryResponse.model_validate(use_case.execute(user.id))


register_shared_routes(router, LOAN_SCOPE, LoanCreate, "debt_id")


@router.get("/{debt_id}/amortization")  # noqa: FAST003  # debt_id va a ScopedLoan
def amortization(loan: ScopedLoan, use_case: GetAmortizationDep) -> dict[str, object]:
    result = use_case.execute(loan)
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
            for item in result.items
        ],
        "missing": result.missing,
        "assumptions": result.assumptions,
    }
