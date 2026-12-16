from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.modules.identity import service
from app.modules.identity.models import User
from app.modules.identity.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.shared.infrastructure.database import get_db

router = APIRouter(prefix="/auth", tags=["Autenticación"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
DbSession = Annotated[Session, Depends(get_db)]


def current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> User:
    from fastapi import HTTPException
    from jwt import InvalidTokenError

    try:
        user_id = decode_access_token(token)
    except (InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            401, "Token inválido o expirado", headers={"WWW-Authenticate": "Bearer"}
        ) from exc
    user = db.get(User, user_id)
    if not user or not user.is_active:
        from fastapi import HTTPException

        raise HTTPException(401, "Usuario no disponible")
    return user


@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: RegisterRequest, db: DbSession) -> User:
    return service.register_user(db, str(payload.email), payload.password)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    return TokenResponse(
        access_token=service.authenticate(db, str(payload.email), payload.password)
    )


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[User, Depends(current_user)]) -> User:
    return user
