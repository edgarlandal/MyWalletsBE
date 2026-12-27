from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.domain.entities import User
from app.modules.auth.domain.repositories import RevokedTokenRepository, UserRepository
from app.modules.auth.infrastructure.mappers import UserMapper
from app.modules.auth.infrastructure.models import RevokedTokenModel, UserModel


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: UUID) -> User | None:
        model = self._session.get(UserModel, user_id)
        return UserMapper.to_entity(model) if model else None

    def get_by_email(self, email: str) -> User | None:
        model = self._session.scalar(select(UserModel).where(UserModel.email == email))
        return UserMapper.to_entity(model) if model else None

    def add(self, user: User) -> None:
        self._session.add(UserMapper.to_model(user))

    def save(self, user: User) -> None:
        self._session.merge(UserMapper.to_model(user))


class SqlAlchemyRevokedTokenRepository(RevokedTokenRepository):
    """shortcut: las filas expiradas no se purgan; agregar un job de limpieza si la tabla crece."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def is_revoked(self, jti: UUID) -> bool:
        return self._session.get(RevokedTokenModel, jti) is not None

    def add(self, jti: UUID, expires_at: datetime) -> None:
        self._session.add(RevokedTokenModel(jti=jti, expires_at=expires_at))
