from app.modules.auth.application.dtos import CredentialsInput
from app.modules.auth.application.ports import PasswordHasher, TokenService
from app.modules.auth.domain.entities import normalize_email
from app.modules.auth.domain.exceptions import InvalidCredentialsError
from app.modules.auth.domain.repositories import UserRepository


class AuthenticateUserUseCase:
    """Valida credenciales y emite un token de acceso."""

    def __init__(
        self, repository: UserRepository, hasher: PasswordHasher, tokens: TokenService
    ) -> None:
        self._repository = repository
        self._hasher = hasher
        self._tokens = tokens

    def execute(self, data: CredentialsInput) -> str:
        user = self._repository.get_by_email(normalize_email(data.email))
        if not user or not user.is_active:
            raise InvalidCredentialsError
        if not self._hasher.verify(data.password, user.password_hash):
            raise InvalidCredentialsError
        return self._tokens.issue(user.id)
