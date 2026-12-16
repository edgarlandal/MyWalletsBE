from uuid import UUID

from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.domain.repositories import LiabilityRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork

# shortcut: solo las primeras 100 deudas activas por usuario; paginar si un usuario tiene más.
MAX_DEBTS_PER_USER = 100


class GenerateNotificationsUseCase:
    """Genera los recordatorios pendientes de todas las deudas activas de todos los usuarios."""

    def __init__(
        self, repository: LiabilityRepository, clock: Clock, uow: AbstractUnitOfWork
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._uow = uow

    def execute(self) -> int:
        with self._uow:
            created = sum(
                self._for_user(user_id) for user_id in self._repository.list_user_ids_with_debts()
            )
            self._uow.commit()
        return created

    def _for_user(self, user_id: UUID) -> int:
        debts, _ = self._repository.list_debts(user_id, None, "active", MAX_DEBTS_PER_USER, 0)
        unique_debts = {debt.id: debt for debt in debts}
        return sum(
            self._repository.generate_debt_notifications(
                user_id, debt, self._clock.today(debt.timezone)
            )
            for debt in unique_debts.values()
        )
