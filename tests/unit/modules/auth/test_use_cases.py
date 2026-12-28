from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from tests.fakes import FakeUnitOfWork

from app.modules.auth.application.dtos import ChangePasswordInput, CredentialsInput
from app.modules.auth.application.ports import TokenClaims
from app.modules.auth.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.auth.application.use_cases.change_password import ChangePasswordUseCase
from app.modules.auth.application.use_cases.get_current_user import GetCurrentUserUseCase
from app.modules.auth.application.use_cases.logout_user import LogoutUserUseCase
from app.modules.auth.application.use_cases.register_user import RegisterUserUseCase
from app.modules.auth.domain.entities import User
from app.modules.auth.domain.exceptions import (
    EmailAlreadyRegisteredError,
    IncorrectCurrentPasswordError,
    InvalidCredentialsError,
    InvalidTokenError,
    PasswordUnchangedError,
    UserUnavailableError,
)
from app.modules.auth.domain.repositories import RevokedTokenRepository, UserRepository


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    def add(self, user: User) -> None:
        self.users[user.id] = user

    def save(self, user: User) -> None:
        self.users[user.id] = user


class InMemoryRevokedTokenRepository(RevokedTokenRepository):
    def __init__(self) -> None:
        self.revoked: dict[UUID, datetime] = {}

    def is_revoked(self, jti: UUID) -> bool:
        return jti in self.revoked

    def add(self, jti: UUID, expires_at: datetime) -> None:
        self.revoked[jti] = expires_at


class FakeThrottle:
    def __init__(self) -> None:
        self.started: list[tuple[str, str]] = []
        self.succeeded: list[tuple[str, str]] = []

    def start(self, email: str, client: str) -> None:
        self.started.append((email, client))

    def succeed(self, email: str, client: str) -> None:
        self.succeeded.append((email, client))


class FakeHasher:
    def __init__(self) -> None:
        self.work = 0

    def hash(self, raw: str) -> str:
        self.work += 1
        return f"hashed:{raw}"

    def verify(self, raw: str, hashed: str) -> bool:
        self.work += 1
        return hashed == f"hashed:{raw}"


EXPIRES_AT = datetime(2030, 1, 1, tzinfo=UTC)


class FakeTokens:
    """El token es el id del usuario; su jti es el mismo id."""

    def issue(self, user_id: UUID, session_version: int) -> str:
        return str(user_id)

    def decode(self, token: str) -> TokenClaims | None:
        try:
            user_id = UUID(token)
        except ValueError:
            return None
        return TokenClaims(user_id=user_id, jti=user_id, expires_at=EXPIRES_AT)


def seeded(is_active: bool = True) -> tuple[InMemoryUserRepository, User]:
    repo = InMemoryUserRepository()
    user = User(
        email="ana@example.com", password_hash="hashed:secret-password", is_active=is_active
    )
    repo.add(user)
    return repo, user


def test_register_user_new_email_normalizes_and_commits() -> None:
    repo, uow = InMemoryUserRepository(), FakeUnitOfWork()

    result = RegisterUserUseCase(repo, uow, FakeHasher(), FakeThrottle()).execute(
        CredentialsInput(" Ana@Example.COM ", "secret-password"), "1.1.1.1"
    )

    assert result.email == "ana@example.com"
    assert repo.users[result.id].password_hash == "hashed:secret-password"
    assert uow.commits == 1


def test_register_user_duplicate_email_raises_conflict() -> None:
    repo, _ = seeded()
    uow = FakeUnitOfWork()

    with pytest.raises(EmailAlreadyRegisteredError):
        RegisterUserUseCase(repo, uow, FakeHasher(), FakeThrottle()).execute(
            CredentialsInput("ANA@example.com", "other-password"), "1.1.1.1"
        )
    assert uow.commits == 0
    assert uow.rollbacks == 1


def test_authenticate_user_valid_credentials_returns_token() -> None:
    repo, user = seeded()

    throttle = FakeThrottle()

    token = AuthenticateUserUseCase(repo, FakeHasher(), FakeTokens(), throttle).execute(
        CredentialsInput("Ana@example.com", "secret-password"), "1.1.1.1"
    )

    assert token == str(user.id)
    assert throttle.succeeded == [("ana@example.com", "1.1.1.1")]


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
    hasher, throttle = FakeHasher(), FakeThrottle()

    with pytest.raises(InvalidCredentialsError):
        AuthenticateUserUseCase(repo, hasher, FakeTokens(), throttle).execute(
            CredentialsInput(email, password), "1.1.1.1"
        )

    # Mismo trabajo de hash en todos los casos: el tiempo no revela si el correo existe.
    assert hasher.work == 1
    assert (len(throttle.started), throttle.succeeded) == (1, [])


def test_get_current_user_valid_token_returns_user() -> None:
    repo, user = seeded()

    result = GetCurrentUserUseCase(repo, InMemoryRevokedTokenRepository(), FakeTokens()).execute(
        str(user.id)
    )

    assert result.id == user.id


def test_get_current_user_invalid_token_raises() -> None:
    repo, _ = seeded()

    with pytest.raises(InvalidTokenError):
        GetCurrentUserUseCase(repo, InMemoryRevokedTokenRepository(), FakeTokens()).execute(
            "not-a-token"
        )


def test_get_current_user_unknown_user_raises() -> None:
    repo, _ = seeded()

    with pytest.raises(UserUnavailableError):
        GetCurrentUserUseCase(repo, InMemoryRevokedTokenRepository(), FakeTokens()).execute(
            str(uuid4())
        )


def test_get_current_user_revoked_token_raises() -> None:
    repo, user = seeded()
    revoked = InMemoryRevokedTokenRepository()
    revoked.add(user.id, EXPIRES_AT)

    with pytest.raises(InvalidTokenError):
        GetCurrentUserUseCase(repo, revoked, FakeTokens()).execute(str(user.id))


def test_logout_user_valid_token_revokes_and_commits() -> None:
    revoked, uow, jti = InMemoryRevokedTokenRepository(), FakeUnitOfWork(), uuid4()

    LogoutUserUseCase(revoked, uow, FakeTokens()).execute(str(jti))

    assert revoked.revoked == {jti: EXPIRES_AT}
    assert uow.commits == 1


@pytest.mark.parametrize("already_revoked", [True, False])
def test_logout_user_invalid_or_revoked_token_raises(already_revoked: bool) -> None:
    revoked, uow, jti = InMemoryRevokedTokenRepository(), FakeUnitOfWork(), uuid4()
    if already_revoked:
        revoked.add(jti, EXPIRES_AT)
    token = str(jti) if already_revoked else "not-a-token"

    with pytest.raises(InvalidTokenError):
        LogoutUserUseCase(revoked, uow, FakeTokens()).execute(token)
    assert (uow.commits, uow.rollbacks) == (0, 1)


def change(
    repo: InMemoryUserRepository, uow: FakeUnitOfWork, user: User, new: str, current: str
) -> None:
    data = ChangePasswordInput(str(user.id), current, new)
    ChangePasswordUseCase(repo, uow, FakeHasher(), FakeTokens(), FakeThrottle()).execute(
        data, "1.1.1.1"
    )


def test_change_password_new_value_rehashes_and_commits() -> None:
    repo, user = seeded()
    uow = FakeUnitOfWork()

    change(repo, uow, user, "nueva-clave-segura", "secret-password")

    assert repo.users[user.id].password_hash == "hashed:nueva-clave-segura"
    assert uow.commits == 1


def test_change_password_same_as_current_raises_and_keeps_hash() -> None:
    repo, user = seeded()
    uow = FakeUnitOfWork()

    with pytest.raises(PasswordUnchangedError):
        change(repo, uow, user, "secret-password", "secret-password")

    assert repo.users[user.id].password_hash == "hashed:secret-password"
    assert (uow.commits, uow.rollbacks) == (0, 1)


@pytest.mark.parametrize("is_active", [True, False])
def test_change_password_missing_or_inactive_user_raises(is_active: bool) -> None:
    repo, user = seeded(is_active)
    target = user if not is_active else User(email="x@example.com", password_hash="h")

    with pytest.raises(UserUnavailableError):
        change(repo, FakeUnitOfWork(), target, "nueva-clave-segura", "secret-password")


def test_change_password_wrong_current_raises_and_keeps_hash() -> None:
    repo, user = seeded()
    uow = FakeUnitOfWork()

    with pytest.raises(IncorrectCurrentPasswordError):
        change(repo, uow, user, "nueva-clave-segura", "otra")

    assert repo.users[user.id].password_hash == "hashed:secret-password"
    assert uow.commits == 0
