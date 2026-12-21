from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.identity.application.dtos import CredentialsInput
from app.modules.identity.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.identity.application.use_cases.register_user import RegisterUserUseCase
from app.modules.identity.presentation.dependencies import (
    CurrentUserDep,
    get_authenticate_user_use_case,
    get_register_user_use_case,
)
from app.modules.identity.presentation.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    use_case: Annotated[RegisterUserUseCase, Depends(get_register_user_use_case)],
) -> UserResponse:
    user = use_case.execute(CredentialsInput(str(payload.email), payload.password))
    return UserResponse.model_validate(user)


@router.post("/login")
def login(
    payload: LoginRequest,
    use_case: Annotated[AuthenticateUserUseCase, Depends(get_authenticate_user_use_case)],
) -> TokenResponse:
    token = use_case.execute(CredentialsInput(str(payload.email), payload.password))
    return TokenResponse(access_token=token)


@router.get("/me")
def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)
