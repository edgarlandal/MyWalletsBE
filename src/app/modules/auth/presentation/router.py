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


def client_host(request: Request) -> str:
    return request.client.host if request.client else ""


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest, request: Request, use_case: RegisterUserDep
) -> UserResponse:
    credentials = CredentialsInput(str(payload.email), payload.password)
    user = use_case.execute(credentials, client_host(request))
    return UserResponse.model_validate(user)


@router.post("/login", status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, request: Request, use_case: AuthenticateUserDep) -> TokenResponse:
    credentials = CredentialsInput(str(payload.email), payload.password)
    token = use_case.execute(credentials, client_host(request))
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
    payload: PasswordChangeRequest,
    request: Request,
    token: TokenDep,
    _: CurrentUserDep,  # rechaza tokens revocados o de sesiones cerradas
    use_case: ChangePasswordDep,
) -> Response:
    data = ChangePasswordInput(token, payload.current_password, payload.new_password)
    use_case.execute(data, client_host(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
