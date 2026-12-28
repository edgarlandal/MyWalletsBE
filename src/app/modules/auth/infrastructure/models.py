from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.base_model import Base


class UserModel(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )

    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        index=True,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )

    # Sube al cambiar la contraseña; los tokens con otra versión dejan de valer.
    session_version: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )

    kept_session_jti: Mapped[UUID | None] = mapped_column(
        Uuid,
        nullable=True,
    )


class RevokedTokenModel(Base):
    __tablename__ = "auth_revoked_tokens"

    jti: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
