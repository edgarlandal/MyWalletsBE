from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.modules.auth.application.dtos import ChangePasswordInput, CredentialsInput
from app.modules.auth.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.modules.auth.application.use_cases.change_password import ChangePasswordUseCase
from app.modules.auth.application.use_cases.logout_user import LogoutUserUseCase
from app.modules.auth.application.use_cases.register_user import RegisterUserUseCase
from app.modules.auth.presentation.dependencies import (
    CurrentUserDep,
    TokenDep,
    get_authenticate_user_use_case,
    get_change_password_use_case,
    get_logout_user_use_case,
    get_register_user_use_case,
)
from app.modules.auth.presentation.schemas import (
    LoginRequest,
    PasswordChangeRequest,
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


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    token: TokenDep,
    use_case: Annotated[LogoutUserUseCase, Depends(get_logout_user_use_case)],
) -> Response:
    use_case.execute(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChangeRequest,
    user: CurrentUserDep,
    use_case: Annotated[ChangePasswordUseCase, Depends(get_change_password_use_case)],
) -> Response:
    use_case.execute(ChangePasswordInput(user.id, payload.new_password))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
