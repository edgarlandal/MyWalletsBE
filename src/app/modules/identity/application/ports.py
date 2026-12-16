from typing import Protocol
from uuid import UUID


class PasswordHasher(Protocol):
    def hash(self, raw: str) -> str: ...

    def verify(self, raw: str, hashed: str) -> bool: ...


class TokenService(Protocol):
    def issue(self, user_id: UUID) -> str: ...

    def decode(self, token: str) -> UUID | None: ...
