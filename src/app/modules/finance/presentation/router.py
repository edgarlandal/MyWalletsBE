from dataclasses import asdict
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.modules.finance.application.dtos import (
    CreateAccountInput,
    CreateTransactionInput,
    UpdateAccountInput,
)
from app.modules.finance.application.use_cases.adjust_account_balance import (
    AdjustAccountBalanceUseCase,
)
from app.modules.finance.application.use_cases.create_account import CreateAccountUseCase
from app.modules.finance.application.use_cases.create_transaction import (
    CreateTransactionUseCase,
)
from app.modules.finance.application.use_cases.get_account_yield import GetAccountYieldUseCase
from app.modules.finance.application.use_cases.get_dashboard_summary import (
    GetDashboardSummaryUseCase,
)
from app.modules.finance.application.use_cases.list_accounts import ListAccountsUseCase
from app.modules.finance.application.use_cases.list_transactions import ListTransactionsUseCase
from app.modules.finance.application.use_cases.update_account import UpdateAccountUseCase
from app.modules.finance.domain.repositories import TransactionFilter
from app.modules.finance.presentation import dependencies as deps
from app.modules.finance.presentation.schemas import (
    AccountCreate,
    AccountResponse,
    AccountUpdate,
    BalanceAdjustment,
    DashboardResponse,
    TransactionCreate,
    TransactionResponse,
    YieldResponse,
)
from app.modules.identity.public_api import CurrentUserDep

router = APIRouter(tags=["Finanzas"])


@router.get("/accounts")
def list_accounts(
    user: CurrentUserDep, use_case: Annotated[ListAccountsUseCase, Depends(deps.get_list_accounts)]
) -> list[AccountResponse]:
    return [AccountResponse.model_validate(a) for a in use_case.execute(user.id)]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    user: CurrentUserDep,
    use_case: Annotated[CreateAccountUseCase, Depends(deps.get_create_account)],
) -> AccountResponse:
    result = use_case.execute(user.id, CreateAccountInput(**payload.model_dump()))
    return AccountResponse.model_validate(result)


@router.patch("/accounts/{account_id}")
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    user: CurrentUserDep,
    use_case: Annotated[UpdateAccountUseCase, Depends(deps.get_update_account)],
) -> AccountResponse:
    data = UpdateAccountInput(**payload.model_dump(exclude_unset=True))
    return AccountResponse.model_validate(use_case.execute(user.id, account_id, data))


@router.get("/accounts/{account_id}/yield")
def account_yield(
    account_id: UUID,
    user: CurrentUserDep,
    use_case: Annotated[GetAccountYieldUseCase, Depends(deps.get_account_yield)],
    days: Annotated[int, Query(ge=1, le=366)] = 30,
) -> YieldResponse:
    return YieldResponse(**asdict(use_case.execute(user.id, account_id, days)))


@router.post("/accounts/{account_id}/balance-adjustments")
def balance_adjustment(
    account_id: UUID,
    payload: BalanceAdjustment,
    user: CurrentUserDep,
    use_case: Annotated[AdjustAccountBalanceUseCase, Depends(deps.get_adjust_balance)],
) -> AccountResponse:
    result = use_case.execute(user.id, account_id, payload.balance, payload.note)
    return AccountResponse.model_validate(result)


@router.get("/transactions")
def list_transactions(
    *,
    user: CurrentUserDep,
    use_case: Annotated[ListTransactionsUseCase, Depends(deps.get_list_transactions)],
    from_date: date | None = None,
    to_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TransactionResponse]:
    filters = TransactionFilter(from_date, to_date, limit, offset)
    return [TransactionResponse.model_validate(t) for t in use_case.execute(user.id, filters)]


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreate,
    user: CurrentUserDep,
    use_case: Annotated[CreateTransactionUseCase, Depends(deps.get_create_transaction)],
) -> TransactionResponse:
    result = use_case.execute(user.id, CreateTransactionInput(**payload.model_dump()))
    return TransactionResponse.model_validate(result)


@router.get("/dashboard/summary")
def dashboard(
    user: CurrentUserDep,
    use_case: Annotated[GetDashboardSummaryUseCase, Depends(deps.get_dashboard_summary)],
) -> DashboardResponse:
    summary = use_case.execute(user.id)
    # El contrato actual expone los importes como strings.
    return DashboardResponse(
        currency=summary.currency,
        account_count=str(summary.account_count),
        cash_balance=str(summary.cash_balance),
        estimated_daily_yield=str(summary.estimated_daily_yield),
    )
