from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4


def normalize_email(email: str) -> str:
    return email.strip().lower()


@dataclass(slots=True)
class User:
    email: str
    password_hash: str
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    session_version: int = 0
    kept_session_jti: UUID | None = None

    def change_password(self, password_hash: str, current_jti: UUID) -> None:
        """Cierra todas las sesiones abiertas salvo la que pidió el cambio."""
        self.password_hash = password_hash
        self.session_version += 1
        self.kept_session_jti = current_jti

    def accepts_session(self, session_version: int, jti: UUID) -> bool:
        return session_version == self.session_version or jti == self.kept_session_jti
