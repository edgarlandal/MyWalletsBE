"""Public account operations for other business modules."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.models import Account, Transaction


def record_liability_payment(
    db: Session, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, debt_name: str
) -> None:
    """Atomically debit an owned account and record a non-consumption payment."""
    account = db.scalar(
        select(Account)
        .where(Account.id == account_id, Account.user_id == user_id)
        .with_for_update()
    )
    if account is None:
        raise HTTPException(404, "La cuenta de origen no existe")
    if account.is_archived:
        raise HTTPException(409, "La cuenta de origen está archivada")
    if account.balance < amount:
        raise HTTPException(409, "Saldo insuficiente en la cuenta de origen")
    account.balance -= amount
    db.add(
        Transaction(
            user_id=user_id,
            account_id=account_id,
            kind="debt_payment",
            amount=amount,
            description=f"Pago de deuda: {debt_name}",
            effective_date=paid_on,
        )
    )


def reverse_liability_payment(
    db: Session, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, debt_name: str
) -> None:
    """Restore account funds after a debt payment is voided."""
    account = db.scalar(
        select(Account)
        .where(Account.id == account_id, Account.user_id == user_id)
        .with_for_update()
    )
    if account is None:
        raise HTTPException(404, "La cuenta de origen no existe")
    account.balance += amount
    db.add(
        Transaction(
            user_id=user_id,
            account_id=account_id,
            kind="debt_payment_reversal",
            amount=amount,
            description=f"Reverso de pago de deuda: {debt_name}",
            effective_date=paid_on,
        )
    )
