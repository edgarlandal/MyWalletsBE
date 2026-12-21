from app.modules.identity.application.dtos import UserOutput
from app.modules.identity.application.ports import TokenService
from app.modules.identity.domain.exceptions import InvalidTokenError, UserUnavailableError
from app.modules.identity.domain.repositories import UserRepository


class GetCurrentUserUseCase:
    """Resuelve el usuario activo dueño de un token de acceso."""

    def __init__(self, repository: UserRepository, tokens: TokenService) -> None:
        self._repository = repository
        self._tokens = tokens

    def execute(self, token: str) -> UserOutput:
        user_id = self._tokens.decode(token)
        if user_id is None:
            raise InvalidTokenError
        user = self._repository.get_by_id(user_id)
        if not user or not user.is_active:
            raise UserUnavailableError
        return UserOutput(id=user.id, email=user.email)
