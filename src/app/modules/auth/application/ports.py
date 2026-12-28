from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class PasswordHasher(Protocol):
    def hash(self, raw: str) -> str: ...

    def verify(self, raw: str, hashed: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class TokenClaims:
    user_id: UUID
    jti: UUID
    expires_at: datetime
    session_version: int = 0


class LoginThrottle(Protocol):
    def start(self, email: str, client: str) -> None: ...

    def succeed(self, email: str, client: str) -> None: ...


class TokenService(Protocol):
    def issue(self, user_id: UUID, session_version: int) -> str: ...

    def decode(self, token: str) -> TokenClaims | None: ...
