from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from app.modules.auth.domain.entities import User


class UserRepository(ABC):
    @abstractmethod
    def get_by_id(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    def add(self, user: User) -> None: ...

    @abstractmethod
    def save(self, user: User) -> None: ...


class RevokedTokenRepository(ABC):
    @abstractmethod
    def is_revoked(self, jti: UUID) -> bool: ...

    @abstractmethod
    def add(self, jti: UUID, expires_at: datetime) -> None: ...
