from dataclasses import asdict
from uuid import UUID

from app.modules.finance.application.dtos import AccountOutput, UpdateAccountInput
from app.modules.finance.application.services import require_account
from app.modules.finance.domain.repositories import AccountRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class UpdateAccountUseCase:
    """Edita los datos descriptivos de una cuenta; el saldo se concilia aparte."""

    def __init__(self, accounts: AccountRepository, uow: AbstractUnitOfWork) -> None:
        self._accounts = accounts
        self._uow = uow

    def execute(self, user_id: UUID, account_id: UUID, data: UpdateAccountInput) -> AccountOutput:
        with self._uow:
            account = require_account(self._accounts, user_id, account_id, lock=True)
            for name, value in asdict(data).items():
                if value is not None:
                    setattr(account, name, value)
            self._accounts.save(account)
            self._uow.commit()
        return AccountOutput.from_entity(account)
