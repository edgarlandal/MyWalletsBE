from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.finance.domain.entities import Account, Transaction
from app.modules.finance.domain.repositories import (
    AccountRepository,
    TransactionFilter,
    TransactionRepository,
)
from app.modules.finance.infrastructure.mappers import AccountMapper, TransactionMapper
from app.modules.finance.infrastructure.models import AccountModel, TransactionModel


class SqlAlchemyAccountRepository(AccountRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: UUID, account_id: UUID, lock: bool = False) -> Account | None:
        stmt = select(AccountModel).where(
            AccountModel.id == account_id, AccountModel.user_id == user_id
        )
        if lock:
            stmt = stmt.with_for_update()
        model = self._session.scalar(stmt)
        return AccountMapper.to_entity(model) if model else None

    def list(self, user_id: UUID, only_active: bool = False) -> list[Account]:
        stmt = select(AccountModel).where(AccountModel.user_id == user_id)
        if only_active:
            stmt = stmt.where(AccountModel.is_archived.is_(False))
        stmt = stmt.order_by(AccountModel.created_at.desc())
        return [AccountMapper.to_entity(m) for m in self._session.scalars(stmt)]

    def add(self, account: Account) -> None:
        self._session.add(AccountMapper.to_model(account))

    def save(self, account: Account) -> None:
        self._session.merge(AccountMapper.to_model(account))


class SqlAlchemyTransactionRepository(TransactionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, transaction: Transaction) -> None:
        self._session.add(TransactionMapper.to_model(transaction))

    def list(self, user_id: UUID, filters: TransactionFilter) -> list[Transaction]:
        stmt = select(TransactionModel).where(
            TransactionModel.user_id == user_id, TransactionModel.voided_at.is_(None)
        )
        if filters.from_date:
            stmt = stmt.where(TransactionModel.effective_date >= filters.from_date)
        if filters.to_date:
            stmt = stmt.where(TransactionModel.effective_date <= filters.to_date)
        stmt = (
            stmt.order_by(TransactionModel.effective_date.desc())
            .limit(filters.limit)
            .offset(filters.offset)
        )
        return [TransactionMapper.to_entity(m) for m in self._session.scalars(stmt)]
