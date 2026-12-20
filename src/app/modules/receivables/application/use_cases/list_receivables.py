from decimal import Decimal
from uuid import UUID

from app.modules.receivables.application.dtos import ReceivableListOutput
from app.modules.receivables.domain.repositories import ReceivableRepository


class ListReceivablesUseCase:
    """Registros del usuario y el total que aún le deben."""

    def __init__(self, repository: ReceivableRepository) -> None:
        self._repository = repository

    def execute(self, user_id: UUID) -> ReceivableListOutput:
        items = self._repository.list_for_user(user_id)
        return ReceivableListOutput(items, sum((item.remaining for item in items), Decimal("0")))
