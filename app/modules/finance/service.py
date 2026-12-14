from datetime import UTC, date, datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.models import Account, Transaction
from app.modules.finance.schemas import AccountCreate, AccountUpdate, TransactionCreate

CENT = Decimal("0.01")


def get_account(db: Session, user_id: UUID, account_id: UUID) -> Account:
    account = db.scalar(select(Account).where(Account.id == account_id, Account.user_id == user_id))
    if not account:
        raise HTTPException(404, "Cuenta no encontrada")
    return account


def create_account(db: Session, user_id: UUID, payload: AccountCreate) -> Account:
    account = Account(user_id=user_id, name=payload.name, product_type=payload.product_type,
                      balance=payload.opening_balance, annual_rate=payload.annual_rate,
                      rate_type=payload.rate_type)
    db.add(account)
    db.commit()
    db.refresh(account)
    return account


def update_account(db: Session, user_id: UUID, account_id: UUID, payload: AccountUpdate) -> Account:
    account = get_account(db, user_id, account_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, field, value)
    db.commit()
    db.refresh(account)
    return account


def create_transaction(db: Session, user_id: UUID, payload: TransactionCreate) -> Transaction:
    account = get_account(db, user_id, payload.account_id)
    if account.is_archived:
        raise HTTPException(409, "No se pueden registrar movimientos en una cuenta archivada")
    transaction = Transaction(user_id=user_id, **payload.model_dump())
    if payload.kind in {"income", "interest"}:
        account.balance += payload.amount
    elif payload.kind in {"expense", "fee"}:
        if account.balance < payload.amount:
            raise HTTPException(409, "Saldo insuficiente; registre un saldo conciliado antes de continuar")
        account.balance -= payload.amount
    else:
        # Un ajuste es explícito y neutral: no se inventa ingreso/gasto ni se asume delta.
        account.balance = payload.amount
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def estimate_yield(account: Account, days: int) -> Decimal:
    if days < 1 or days > 366:
        raise HTTPException(422, "El periodo debe estar entre 1 y 366 días")
    balance = Decimal(account.balance)
    rate = Decimal(account.annual_rate)
    fraction = Decimal(days) / Decimal(365)
    if account.rate_type == "effective":
        future = balance * ((Decimal(1) + rate) ** fraction)
        result = future - balance
    else:
        result = balance * rate * fraction
    return result.quantize(CENT, rounding=ROUND_HALF_UP)


def update_balance(db: Session, account: Account, user_id: UUID, balance: Decimal, note: str) -> Account:
    previous = account.balance
    account.balance = balance
    adjustment = Transaction(user_id=user_id, account_id=account.id, kind="adjustment",
                             amount=balance, description=f"Conciliación: {note} (saldo anterior {previous})",
                             effective_date=date.today())
    db.add(adjustment)
    db.commit()
    db.refresh(account)
    return account
