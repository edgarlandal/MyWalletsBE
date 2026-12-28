from app.modules.auth.domain.entities import User
from app.modules.auth.infrastructure.models import UserModel


class UserMapper:
    @staticmethod
    def to_entity(model: UserModel) -> User:
        return User(
            id=model.id,
            email=model.email,
            password_hash=model.password_hash,
            is_active=model.is_active,
            created_at=model.created_at,
            session_version=model.session_version,
            kept_session_jti=model.kept_session_jti,
        )

    @staticmethod
    def to_model(entity: User) -> UserModel:
        return UserModel(
            id=entity.id,
            email=entity.email,
            password_hash=entity.password_hash,
            is_active=entity.is_active,
            created_at=entity.created_at,
            session_version=entity.session_version,
            kept_session_jti=entity.kept_session_jti,
        )
