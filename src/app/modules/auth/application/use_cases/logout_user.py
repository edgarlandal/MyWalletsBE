from app.modules.auth.application.ports import TokenService
from app.modules.auth.domain.exceptions import InvalidTokenError
from app.modules.auth.domain.repositories import RevokedTokenRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class LogoutUserUseCase:
    """Revoca el token de acceso actual hasta su expiración."""

    def __init__(
        self, revoked: RevokedTokenRepository, uow: AbstractUnitOfWork, tokens: TokenService
    ) -> None:
        self._revoked = revoked
        self._uow = uow
        self._tokens = tokens

    def execute(self, token: str) -> None:
        claims = self._tokens.decode(token)
        with self._uow:
            if claims is None or self._revoked.is_revoked(claims.jti):
                raise InvalidTokenError
            self._revoked.add(claims.jti, claims.expires_at)
            self._uow.commit()
