from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import Argon2PasswordHasher, JwtTokenService
from app.modules.auth.application.dtos import UserOutput
from app.modules.auth.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.auth.application.use_cases.change_password import ChangePasswordUseCase
from app.modules.auth.application.use_cases.get_current_user import GetCurrentUserUseCase
from app.modules.auth.application.use_cases.logout_user import LogoutUserUseCase
from app.modules.auth.application.use_cases.register_user import RegisterUserUseCase
from app.modules.auth.infrastructure.login_throttle import (
    MAX_REGISTRATIONS_PER_CLIENT,
    InMemoryLoginThrottle,
)
from app.modules.auth.infrastructure.repositories import (
    SqlAlchemyRevokedTokenRepository,
    SqlAlchemyUserRepository,
)
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
TokenDep = Annotated[str, Depends(oauth2_scheme)]
_login_throttle = InMemoryLoginThrottle()


def new_register_throttle() -> InMemoryLoginThrottle:
    return InMemoryLoginThrottle(
        max_per_email=MAX_REGISTRATIONS_PER_CLIENT, max_per_client=MAX_REGISTRATIONS_PER_CLIENT
    )


_register_throttle = new_register_throttle()


def get_login_throttle() -> InMemoryLoginThrottle:
    return _login_throttle


def get_register_throttle() -> InMemoryLoginThrottle:
    return _register_throttle


LoginThrottleDep = Annotated[InMemoryLoginThrottle, Depends(get_login_throttle)]
RegisterThrottleDep = Annotated[InMemoryLoginThrottle, Depends(get_register_throttle)]


def get_register_user_use_case(
    session: SessionDep, throttle: RegisterThrottleDep
) -> RegisterUserUseCase:
    return RegisterUserUseCase(
        SqlAlchemyUserRepository(session),
        SqlAlchemyUnitOfWork(session),
        Argon2PasswordHasher(),
        throttle,
    )


def get_change_password_use_case(
    session: SessionDep, throttle: LoginThrottleDep
) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(
        SqlAlchemyUserRepository(session),
        SqlAlchemyUnitOfWork(session),
        Argon2PasswordHasher(),
        JwtTokenService(),
        throttle,
    )


def get_authenticate_user_use_case(
    session: SessionDep, throttle: LoginThrottleDep
) -> AuthenticateUserUseCase:
    return AuthenticateUserUseCase(
        SqlAlchemyUserRepository(session), Argon2PasswordHasher(), JwtTokenService(), throttle
    )


def get_logout_user_use_case(session: SessionDep) -> LogoutUserUseCase:
    return LogoutUserUseCase(
        SqlAlchemyRevokedTokenRepository(session), SqlAlchemyUnitOfWork(session), JwtTokenService()
    )


def current_user(token: TokenDep, session: SessionDep) -> UserOutput:
    return GetCurrentUserUseCase(
        SqlAlchemyUserRepository(session),
        SqlAlchemyRevokedTokenRepository(session),
        JwtTokenService(),
    ).execute(token)


CurrentUserDep = Annotated[UserOutput, Depends(current_user)]
RegisterUserDep = Annotated[RegisterUserUseCase, Depends(get_register_user_use_case)]
AuthenticateUserDep = Annotated[AuthenticateUserUseCase, Depends(get_authenticate_user_use_case)]
LogoutUserDep = Annotated[LogoutUserUseCase, Depends(get_logout_user_use_case)]
ChangePasswordDep = Annotated[ChangePasswordUseCase, Depends(get_change_password_use_case)]
