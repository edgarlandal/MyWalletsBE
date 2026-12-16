from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance import service
from app.modules.finance.models import Account, Transaction
from app.modules.finance.schemas import (
    AccountCreate,
    AccountResponse,
    AccountUpdate,
    BalanceAdjustment,
    TransactionCreate,
    TransactionResponse,
    YieldResponse,
)
from app.modules.identity.models import User
from app.modules.identity.router import current_user
from app.shared.infrastructure.database import get_db

router = APIRouter(tags=["Finanzas"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(current_user)]


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(db: DbSession, user: CurrentUser) -> list[Account]:
    return list(
        db.scalars(
            select(Account).where(Account.user_id == user.id).order_by(Account.created_at.desc())
        )
    )


@router.post("/accounts", response_model=AccountResponse, status_code=201)
def create_account(payload: AccountCreate, db: DbSession, user: CurrentUser) -> Account:
    return service.create_account(db, user.id, payload)


@router.patch("/accounts/{account_id}", response_model=AccountResponse)
def update_account(
    account_id: UUID, payload: AccountUpdate, db: DbSession, user: CurrentUser
) -> Account:
    return service.update_account(db, user.id, account_id, payload)


@router.get("/accounts/{account_id}/yield")
def account_yield(
    account_id: UUID,
    db: DbSession,
    user: CurrentUser,
    days: Annotated[int, Query(ge=1, le=366)] = 30,
) -> YieldResponse:
    account = service.get_account(db, user.id, account_id)
    return YieldResponse(
        account_id=account.id,
        balance_base=account.balance,
        annual_rate=account.annual_rate,
        rate_type=account.rate_type,
        period_days=days,
        estimated_yield=service.estimate_yield(account, days),
    )


@router.post("/accounts/{account_id}/balance-adjustments", response_model=AccountResponse)
def balance_adjustment(
    account_id: UUID, payload: BalanceAdjustment, db: DbSession, user: CurrentUser
) -> Account:
    account = service.get_account(db, user.id, account_id)
    return service.update_balance(db, account, user.id, payload.balance, payload.note)


@router.get("/transactions", response_model=list[TransactionResponse])
def list_transactions(
    db: DbSession,
    user: CurrentUser,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Transaction]:
    query = select(Transaction).where(
        Transaction.user_id == user.id, Transaction.voided_at.is_(None)
    )
    if from_date:
        query = query.where(Transaction.effective_date >= from_date)
    if to_date:
        query = query.where(Transaction.effective_date <= to_date)
    return list(
        db.scalars(query.order_by(Transaction.effective_date.desc()).limit(limit).offset(offset))
    )


@router.post("/transactions", response_model=TransactionResponse, status_code=201)
def create_transaction(payload: TransactionCreate, db: DbSession, user: CurrentUser) -> Transaction:
    return service.create_transaction(db, user.id, payload)


@router.get("/dashboard/summary")
def dashboard(db: DbSession, user: CurrentUser) -> dict[str, str]:
    accounts = list(
        db.scalars(
            select(Account).where(Account.user_id == user.id, Account.is_archived.is_(False))
        )
    )
    return {
        "currency": "MXN",
        "account_count": str(len(accounts)),
        "cash_balance": str(sum((a.balance for a in accounts), start=0)),
        "estimated_daily_yield": str(
            sum((service.estimate_yield(a, 1) for a in accounts), start=0)
        ),
    }
