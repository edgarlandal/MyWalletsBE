from app.modules.auth.application.dtos import CredentialsInput
from app.modules.auth.application.ports import LoginThrottle, PasswordHasher, TokenService
from app.modules.auth.domain.entities import normalize_email
from app.modules.auth.domain.exceptions import InvalidCredentialsError
from app.modules.auth.domain.repositories import UserRepository


class AuthenticateUserUseCase:
    """Valida credenciales y emite un token de acceso."""

    def __init__(
        self,
        repository: UserRepository,
        hasher: PasswordHasher,
        tokens: TokenService,
        throttle: LoginThrottle,
    ) -> None:
        self._repository = repository
        self._hasher = hasher
        self._tokens = tokens
        self._throttle = throttle

    def execute(self, data: CredentialsInput, client: str) -> str:
        email = normalize_email(data.email)
        self._throttle.start(email, client)
        user = self._repository.get_by_email(email)
        if not user or not user.is_active:
            # Cuesta lo mismo que verificar: el tiempo de respuesta no delata qué correos existen.
            self._hasher.hash(data.password)
            raise InvalidCredentialsError
        if not self._hasher.verify(data.password, user.password_hash):
            raise InvalidCredentialsError
        self._throttle.succeed(email, client)
        return self._tokens.issue(user.id, user.session_version)
