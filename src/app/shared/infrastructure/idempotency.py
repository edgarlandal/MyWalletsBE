"""Claves de idempotencia: un reintento recibe la primera respuesta sin repetir el cambio."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.shared.domain.exceptions import ConflictError
from app.shared.infrastructure.base_model import Base
from app.shared.infrastructure.unit_of_work import deferred_commit


class IdempotencyKeyModel(Base):
    """shortcut: las claves no se purgan; agregar un job de limpieza si la tabla crece."""

    __tablename__ = "idempotency_keys"

    user_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    signature: Mapped[str] = mapped_column(String(64))
    response: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


def run_once(
    session: Session, user_id: UUID, key: str, signature: str, action: Callable[[], str]
) -> str:
    """Ejecuta `action` y guarda su respuesta en la misma transacción, o devuelve la guardada."""
    record = IdempotencyKeyModel(user_id=user_id, key=key, signature=signature)
    try:
        # Si otra solicitud usa la misma clave, el INSERT espera a que termine.
        with session.begin_nested():
            session.add(record)
    except IntegrityError:
        previous = session.get(IdempotencyKeyModel, (user_id, key))
        if previous is None:
            raise
        if previous.signature != signature:
            raise ConflictError(
                "La clave de idempotencia ya se usó con otros datos"
            ) from None
        return previous.response
    with deferred_commit(session):
        record.response = action()
    session.commit()
    return record.response
