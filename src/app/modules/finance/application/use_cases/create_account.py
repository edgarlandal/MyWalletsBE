from uuid import UUID

from app.modules.finance.application.dtos import AccountOutput, CreateAccountInput
from app.modules.finance.domain.entities import Account
from app.modules.finance.domain.repositories import AccountRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateAccountUseCase:
    """Abre una cuenta con su saldo inicial."""

    def __init__(self, accounts: AccountRepository, uow: AbstractUnitOfWork) -> None:
        self._accounts = accounts
        self._uow = uow

    def execute(self, user_id: UUID, data: CreateAccountInput) -> AccountOutput:
        account = Account(
            user_id=user_id,
            name=data.name,
            product_type=data.product_type,
            balance=data.opening_balance,
            annual_rate=data.annual_rate,
            rate_type=data.rate_type,
        )
        with self._uow:
            self._accounts.add(account)
            self._uow.commit()
        return AccountOutput.from_entity(account)
