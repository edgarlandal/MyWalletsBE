from uuid import UUID

from app.modules.finance.application.dtos import AccountOutput
from app.modules.finance.domain.repositories import AccountRepository


class ListAccountsUseCase:
    """Lista las cuentas del usuario, las más recientes primero."""

    def __init__(self, accounts: AccountRepository) -> None:
        self._accounts = accounts

    def execute(self, user_id: UUID) -> list[AccountOutput]:
        return [AccountOutput.from_entity(a) for a in self._accounts.list(user_id)]
