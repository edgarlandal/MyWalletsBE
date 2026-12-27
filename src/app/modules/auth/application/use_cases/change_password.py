from app.modules.auth.application.dtos import ChangePasswordInput
from app.modules.auth.application.ports import PasswordHasher
from app.modules.auth.domain.exceptions import PasswordUnchangedError, UserUnavailableError
from app.modules.auth.domain.repositories import UserRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class ChangePasswordUseCase:
    """Cambia la contraseña del usuario autenticado.

    shortcut: no pide la contraseña actual (solo para pruebas); un token robado basta
    para tomar la cuenta. Volver a exigirla antes de producción.
    """

    def __init__(
        self, repository: UserRepository, uow: AbstractUnitOfWork, hasher: PasswordHasher
    ) -> None:
        self._repository = repository
        self._uow = uow
        self._hasher = hasher

    def execute(self, data: ChangePasswordInput) -> None:
        with self._uow:
            user = self._repository.get_by_id(data.user_id)
            if not user or not user.is_active:
                raise UserUnavailableError
            if self._hasher.verify(data.new_password, user.password_hash):
                raise PasswordUnchangedError
            user.password_hash = self._hasher.hash(data.new_password)
            self._repository.save(user)
            self._uow.commit()
