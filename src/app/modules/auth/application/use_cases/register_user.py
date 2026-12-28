from app.modules.auth.application.dtos import CredentialsInput, UserOutput
from app.modules.auth.application.ports import LoginThrottle, PasswordHasher
from app.modules.auth.domain.entities import User, normalize_email
from app.modules.auth.domain.exceptions import EmailAlreadyRegisteredError
from app.modules.auth.domain.repositories import UserRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class RegisterUserUseCase:
    """Crea una cuenta de usuario con correo único y contraseña hasheada."""

    def __init__(
        self,
        repository: UserRepository,
        uow: AbstractUnitOfWork,
        hasher: PasswordHasher,
        throttle: LoginThrottle,
    ) -> None:
        self._repository = repository
        self._uow = uow
        self._hasher = hasher
        self._throttle = throttle

    def execute(self, data: CredentialsInput, client: str) -> UserOutput:
        email = normalize_email(data.email)
        # Cuenta también las altas correctas: el límite frena la creación masiva de cuentas.
        self._throttle.start(email, client)
        with self._uow:
            if self._repository.get_by_email(email):
                raise EmailAlreadyRegisteredError
            user = User(email=email, password_hash=self._hasher.hash(data.password))
            self._repository.add(user)
            self._uow.commit()
        return UserOutput(id=user.id, email=user.email)
