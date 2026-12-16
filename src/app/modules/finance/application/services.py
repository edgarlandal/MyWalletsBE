from uuid import UUID

from app.modules.finance.domain.entities import Account
from app.modules.finance.domain.exceptions import AccountNotFoundError
from app.modules.finance.domain.repositories import AccountRepository


def require_account(
    repository: AccountRepository,
    user_id: UUID,
    account_id: UUID,
    lock: bool = False,
    message: str = "Cuenta no encontrada",
) -> Account:
    account = repository.get(user_id, account_id, lock=lock)
    if account is None:
        raise AccountNotFoundError(message)
    return account
