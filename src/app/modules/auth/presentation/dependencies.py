from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import Argon2PasswordHasher, JwtTokenService
from app.modules.identity.application.dtos import UserOutput
from app.modules.identity.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.identity.application.use_cases.get_current_user import GetCurrentUserUseCase
from app.modules.identity.application.use_cases.register_user import RegisterUserUseCase
from app.modules.identity.infrastructure.repositories import SqlAlchemyUserRepository
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_register_user_use_case(session: SessionDep) -> RegisterUserUseCase:
    return RegisterUserUseCase(
        SqlAlchemyUserRepository(session), SqlAlchemyUnitOfWork(session), Argon2PasswordHasher()
    )


def get_authenticate_user_use_case(session: SessionDep) -> AuthenticateUserUseCase:
    return AuthenticateUserUseCase(
        SqlAlchemyUserRepository(session), Argon2PasswordHasher(), JwtTokenService()
    )


def current_user(token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep) -> UserOutput:
    return GetCurrentUserUseCase(SqlAlchemyUserRepository(session), JwtTokenService()).execute(
        token
    )


CurrentUserDep = Annotated[UserOutput, Depends(current_user)]
