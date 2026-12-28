from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.modules.auth.application.ports import TokenClaims

ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"  # noqa: S105  # tipo de token, no un secreto


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = PasswordHash.recommended()

    def hash(self, raw: str) -> str:
        return self._hasher.hash(raw)

    def verify(self, raw: str, hashed: str) -> bool:
        return self._hasher.verify(raw, hashed)


class JwtTokenService:
    def issue(self, user_id: UUID, session_version: int) -> str:
        settings = get_settings()
        now = datetime.now(UTC)
        payload = {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
            "type": ACCESS_TOKEN_TYPE,
            "jti": str(uuid4()),
            "ver": session_version,
        }
        return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=ALGORITHM)

    def decode(self, token: str) -> TokenClaims | None:
        """Devuelve los claims del token o None si es inválido o expiró."""
        secret = get_settings().jwt_secret_key.get_secret_value()
        try:
            payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
            if payload.get("type") != ACCESS_TOKEN_TYPE:
                return None
            return TokenClaims(
                user_id=UUID(payload["sub"]),
                jti=UUID(payload["jti"]),
                expires_at=datetime.fromtimestamp(payload["exp"], UTC),
                session_version=int(payload.get("ver", 0)),
            )
        except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
            return None
