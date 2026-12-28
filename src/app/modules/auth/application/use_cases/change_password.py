from app.modules.auth.application.dtos import ChangePasswordInput
from app.modules.auth.application.ports import LoginThrottle, PasswordHasher, TokenService
from app.modules.auth.domain.exceptions import (
    IncorrectCurrentPasswordError,
    InvalidTokenError,
    PasswordUnchangedError,
    UserUnavailableError,
)
from app.modules.auth.domain.repositories import UserRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class ChangePasswordUseCase:
    """Cambia la contraseña verificando la actual y cierra las demás sesiones."""

    def __init__(
        self,
        repository: UserRepository,
        uow: AbstractUnitOfWork,
        hasher: PasswordHasher,
        tokens: TokenService,
        throttle: LoginThrottle,
    ) -> None:
        self._repository = repository
        self._uow = uow
        self._hasher = hasher
        self._tokens = tokens
        self._throttle = throttle

    def execute(self, data: ChangePasswordInput, client: str) -> None:
        claims = self._tokens.decode(data.token)
        if claims is None:
            raise InvalidTokenError
        with self._uow:
            user = self._repository.get_by_id(claims.user_id)
            if not user or not user.is_active:
                raise UserUnavailableError
            # Mismo límite que el login: con un token robado no se puede adivinar la contraseña.
            self._throttle.start(user.email, client)
            if not self._hasher.verify(data.current_password, user.password_hash):
                raise IncorrectCurrentPasswordError
            self._throttle.succeed(user.email, client)
            if data.new_password == data.current_password:
                raise PasswordUnchangedError
            user.change_password(self._hasher.hash(data.new_password), claims.jti)
            self._repository.save(user)
            self._uow.commit()
