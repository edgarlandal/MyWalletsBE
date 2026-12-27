from abc import ABC, abstractmethod
from uuid import UUID

from app.modules.receivables.domain.entities import Receivable


class ReceivableRepository(ABC):
    @abstractmethod
    def add(self, receivable: Receivable) -> None: ...

    @abstractmethod
    def save(self, receivable: Receivable) -> None: ...

    @abstractmethod
    def get(self, user_id: UUID, receivable_id: UUID) -> Receivable | None: ...

    @abstractmethod
    def list_for_user(self, user_id: UUID) -> list[Receivable]: ...

    @abstractmethod
    def delete(self, receivable: Receivable) -> None: ...
