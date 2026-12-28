from dataclasses import asdict
from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.core.idempotency import IdempotencyDep
from app.modules.auth.public_api import CurrentUserDep
from app.modules.finance.application.dtos import (
    CreateAccountInput,
    CreateTransactionInput,
    ListTransactionsQuery,
    UpdateAccountInput,
)
from app.modules.finance.presentation.dependencies import (
    AdjustBalanceDep,
    CreateAccountDep,
    CreateTransactionDep,
    GetAccountYieldDep,
    GetDashboardSummaryDep,
    ListAccountsDep,
    ListTransactionsDep,
    UpdateAccountDep,
)
from app.modules.finance.presentation.schemas import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
    BalanceAdjustmentRequest,
    DashboardResponse,
    TransactionCreateRequest,
    TransactionResponse,
    YieldResponse,
)

router = APIRouter(tags=["Finanzas"])


@router.get("/accounts", status_code=status.HTTP_200_OK)
def list_accounts(user: CurrentUserDep, use_case: ListAccountsDep) -> list[AccountResponse]:
    return [AccountResponse.model_validate(a) for a in use_case.execute(user.id)]


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreateRequest,
    user: CurrentUserDep,
    use_case: CreateAccountDep,
    idempotency: IdempotencyDep,
) -> AccountResponse:
    data = CreateAccountInput(**payload.model_dump())
    return idempotency.once(
        user.id, payload, AccountResponse, lambda: use_case.execute(user.id, data)
    )


@router.patch("/accounts/{account_id}", status_code=status.HTTP_200_OK)
def update_account(
    account_id: UUID,
    payload: AccountUpdateRequest,
    user: CurrentUserDep,
    use_case: UpdateAccountDep,
) -> AccountResponse:
    data = UpdateAccountInput(**payload.model_dump(exclude_unset=True))
    return AccountResponse.model_validate(use_case.execute(user.id, account_id, data))


@router.get("/accounts/{account_id}/yield", status_code=status.HTTP_200_OK)
def account_yield(
    account_id: UUID,
    user: CurrentUserDep,
    use_case: GetAccountYieldDep,
    days: Annotated[int, Query(ge=1, le=366)] = 30,
) -> YieldResponse:
    return YieldResponse(**asdict(use_case.execute(user.id, account_id, days)))


@router.post("/accounts/{account_id}/balance-adjustments", status_code=status.HTTP_200_OK)
def balance_adjustment(
    account_id: UUID,
    payload: BalanceAdjustmentRequest,
    user: CurrentUserDep,
    use_case: AdjustBalanceDep,
    idempotency: IdempotencyDep,
) -> AccountResponse:
    return idempotency.once(
        user.id,
        payload,
        AccountResponse,
        lambda: use_case.execute(user.id, account_id, payload.balance, payload.note),
    )


@router.get("/transactions", status_code=status.HTTP_200_OK)
def list_transactions(
    *,
    user: CurrentUserDep,
    use_case: ListTransactionsDep,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TransactionResponse]:
    query = ListTransactionsQuery(from_date, to_date, limit, offset)
    return [TransactionResponse.model_validate(t) for t in use_case.execute(user.id, query)]


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreateRequest,
    user: CurrentUserDep,
    use_case: CreateTransactionDep,
    idempotency: IdempotencyDep,
) -> TransactionResponse:
    data = CreateTransactionInput(**payload.model_dump())
    return idempotency.once(
        user.id, payload, TransactionResponse, lambda: use_case.execute(user.id, data)
    )


@router.get("/dashboard/summary", status_code=status.HTTP_200_OK)
def dashboard(user: CurrentUserDep, use_case: GetDashboardSummaryDep) -> DashboardResponse:
    summary = use_case.execute(user.id)
    # El contrato actual expone los importes como strings.
    return DashboardResponse(
        currency=summary.currency,
        account_count=str(summary.account_count),
        cash_balance=str(summary.cash_balance),
        estimated_daily_yield=str(summary.estimated_daily_yield),
    )
