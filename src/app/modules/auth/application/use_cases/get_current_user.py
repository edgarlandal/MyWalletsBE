from app.modules.auth.application.dtos import UserOutput
from app.modules.auth.application.ports import TokenService
from app.modules.auth.domain.exceptions import InvalidTokenError, UserUnavailableError
from app.modules.auth.domain.repositories import RevokedTokenRepository, UserRepository


class GetCurrentUserUseCase:
    """Resuelve el usuario activo dueño de un token de acceso no revocado."""

    def __init__(
        self, repository: UserRepository, revoked: RevokedTokenRepository, tokens: TokenService
    ) -> None:
        self._repository = repository
        self._revoked = revoked
        self._tokens = tokens

    def execute(self, token: str) -> UserOutput:
        claims = self._tokens.decode(token)
        if claims is None or self._revoked.is_revoked(claims.jti):
            raise InvalidTokenError
        user = self._repository.get_by_id(claims.user_id)
        if not user or not user.is_active:
            raise UserUnavailableError
        if not user.accepts_session(claims.session_version, claims.jti):
            raise InvalidTokenError
        return UserOutput(id=user.id, email=user.email)
