from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.modules.finance.domain.entities import Account, Transaction


@dataclass(frozen=True, slots=True)
class TransactionFilter:
    from_date: date | None
    to_date: date | None
    limit: int
    offset: int


class AccountRepository(ABC):
    @abstractmethod
    def get(self, user_id: UUID, account_id: UUID, lock: bool = False) -> Account | None: ...

    @abstractmethod
    def list(self, user_id: UUID, only_active: bool = False) -> list[Account]: ...

    @abstractmethod
    def add(self, account: Account) -> None: ...

    @abstractmethod
    def save(self, account: Account) -> None: ...


class TransactionRepository(ABC):
    @abstractmethod
    def add(self, transaction: Transaction) -> None: ...

    @abstractmethod
    def list(self, user_id: UUID, filters: TransactionFilter) -> list[Transaction]: ...
