from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CredentialsInput:
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class UserOutput:
    id: UUID
    email: str


@dataclass(frozen=True, slots=True)
class ChangePasswordInput:
    token: str
    current_password: str
    new_password: str
