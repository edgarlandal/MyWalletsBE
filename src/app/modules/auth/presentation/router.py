from fastapi import APIRouter, Request, Response, status

from app.modules.auth.application.dtos import ChangePasswordInput, CredentialsInput
from app.modules.auth.presentation.dependencies import (
    AuthenticateUserDep,
    ChangePasswordDep,
    CurrentUserDep,
    LogoutUserDep,
    RegisterUserDep,
    TokenDep,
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
def register(payload: RegisterRequest, use_case: RegisterUserDep) -> UserResponse:
    user = use_case.execute(CredentialsInput(str(payload.email), payload.password))
    return UserResponse.model_validate(user)


@router.post("/login", status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, request: Request, use_case: AuthenticateUserDep) -> TokenResponse:
    client = request.client.host if request.client else ""
    token = use_case.execute(CredentialsInput(str(payload.email), payload.password), client)
    return TokenResponse(access_token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: TokenDep, use_case: LogoutUserDep) -> Response:
    use_case.execute(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", status_code=status.HTTP_200_OK)
def me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChangeRequest, user: CurrentUserDep, use_case: ChangePasswordDep
) -> Response:
    use_case.execute(ChangePasswordInput(user.id, payload.new_password))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
