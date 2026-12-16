from app.modules.identity.application.dtos import CredentialsInput, UserOutput
from app.modules.identity.application.ports import PasswordHasher
from app.modules.identity.domain.entities import User, normalize_email
from app.modules.identity.domain.exceptions import EmailAlreadyRegisteredError
from app.modules.identity.domain.repositories import UserRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class RegisterUserUseCase:
    """Crea una cuenta de usuario con correo único y contraseña hasheada."""

    def __init__(
        self, repository: UserRepository, uow: AbstractUnitOfWork, hasher: PasswordHasher
    ) -> None:
        self._repository = repository
        self._uow = uow
        self._hasher = hasher

    def execute(self, data: CredentialsInput) -> UserOutput:
        email = normalize_email(data.email)
        with self._uow:
            if self._repository.get_by_email(email):
                raise EmailAlreadyRegisteredError
            user = User(email=email, password_hash=self._hasher.hash(data.password))
            self._repository.add(user)
            self._uow.commit()
        return UserOutput(id=user.id, email=user.email)
