"""Endpoints de deudas no revolventes: préstamos personales, automotrices, hipotecas y otras."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query

from app.modules.liabilities.domain.amortization import calculate_amortization
from app.modules.liabilities.presentation.common import (
    LOAN_SCOPE,
    CurrentUser,
    UseCases,
    liability_errors,
    list_page,
    load_scoped,
    register_shared_routes,
)
from app.modules.liabilities.presentation.schemas import DebtPage, LoanCreate, LoanKindInput

router = APIRouter(prefix="/debts", tags=["Deudas"])
DebtId = Annotated[UUID, Path(alias="debt_id")]


@router.get("")
def list_debts(
    service: UseCases,
    user: CurrentUser,
    kind: LoanKindInput | None = None,
    status: Literal["active", "settled", "archived"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DebtPage:
    kinds = frozenset({kind}) if kind else LOAN_SCOPE.kinds
    with liability_errors():
        return list_page(service, user.id, kinds, status, limit, offset)


register_shared_routes(router, LOAN_SCOPE, LoanCreate, "debt_id")


@router.get("/{debt_id}/amortization")
def amortization(debt_id: DebtId, service: UseCases, user: CurrentUser) -> dict[str, object]:
    with liability_errors():
        debt = load_scoped(service, user.id, debt_id, LOAN_SCOPE)
        missing = []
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
