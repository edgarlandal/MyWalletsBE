from uuid import UUID, uuid4

import pytest
from tests.fakes import FakeUnitOfWork

from app.modules.identity.application.dtos import CredentialsInput
from app.modules.identity.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.identity.application.use_cases.get_current_user import GetCurrentUserUseCase
from app.modules.identity.application.use_cases.register_user import RegisterUserUseCase
from app.modules.identity.domain.entities import User
from app.modules.identity.domain.exceptions import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidTokenError,
    UserUnavailableError,
)
from app.modules.identity.domain.repositories import UserRepository


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    def add(self, user: User) -> None:
        self.users[user.id] = user


class FakeHasher:
    def hash(self, raw: str) -> str:
        return f"hashed:{raw}"

    def verify(self, raw: str, hashed: str) -> bool:
        return hashed == f"hashed:{raw}"


class FakeTokens:
    def issue(self, user_id: UUID) -> str:
        return str(user_id)

    def decode(self, token: str) -> UUID | None:
        try:
            return UUID(token)
        except ValueError:
            return None


def seeded(is_active: bool = True) -> tuple[InMemoryUserRepository, User]:
    repo = InMemoryUserRepository()
    user = User(
        email="ana@example.com", password_hash="hashed:secret-password", is_active=is_active
    )
    repo.add(user)
    return repo, user


def test_register_user_new_email_normalizes_and_commits() -> None:
    repo, uow = InMemoryUserRepository(), FakeUnitOfWork()

    result = RegisterUserUseCase(repo, uow, FakeHasher()).execute(
        CredentialsInput(" Ana@Example.COM ", "secret-password")
    )

    assert result.email == "ana@example.com"
    assert repo.users[result.id].password_hash == "hashed:secret-password"
    assert uow.commits == 1


def test_register_user_duplicate_email_raises_conflict() -> None:
    repo, _ = seeded()
    uow = FakeUnitOfWork()

    with pytest.raises(EmailAlreadyRegisteredError):
        RegisterUserUseCase(repo, uow, FakeHasher()).execute(
            CredentialsInput("ANA@example.com", "other-password")
        )
    assert uow.commits == 0
    assert uow.rollbacks == 1


def test_authenticate_user_valid_credentials_returns_token() -> None:
    repo, user = seeded()

    token = AuthenticateUserUseCase(repo, FakeHasher(), FakeTokens()).execute(
        CredentialsInput("ana@example.com", "secret-password")
    )

    assert token == str(user.id)


@pytest.mark.parametrize(
    ("email", "password", "is_active"),
    [
        ("ana@example.com", "wrong", True),
        ("nadie@example.com", "secret-password", True),
        ("ana@example.com", "secret-password", False),
    ],
)
def test_authenticate_user_bad_credentials_raises(
    email: str, password: str, is_active: bool
) -> None:
    repo, _ = seeded(is_active)

    with pytest.raises(InvalidCredentialsError):
        AuthenticateUserUseCase(repo, FakeHasher(), FakeTokens()).execute(
            CredentialsInput(email, password)
        )


def test_get_current_user_valid_token_returns_user() -> None:
    repo, user = seeded()

    result = GetCurrentUserUseCase(repo, FakeTokens()).execute(str(user.id))

    assert result.id == user.id


def test_get_current_user_invalid_token_raises() -> None:
    repo, _ = seeded()

    with pytest.raises(InvalidTokenError):
        GetCurrentUserUseCase(repo, FakeTokens()).execute("not-a-token")


def test_get_current_user_unknown_user_raises() -> None:
    repo, _ = seeded()

    with pytest.raises(UserUnavailableError):
        GetCurrentUserUseCase(repo, FakeTokens()).execute(str(uuid4()))
