from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.finance.application.dtos import AccountOutput
from app.modules.finance.application.services import require_account
from app.modules.finance.domain.entities import Transaction, TransactionKind
from app.modules.finance.domain.repositories import AccountRepository, TransactionRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class AdjustAccountBalanceUseCase:
    """Concilia el saldo y deja un movimiento de ajuste como rastro."""

    def __init__(
        self,
        accounts: AccountRepository,
        transactions: TransactionRepository,
        uow: AbstractUnitOfWork,
    ) -> None:
        self._accounts = accounts
        self._transactions = transactions
        self._uow = uow

    def execute(
        self, user_id: UUID, account_id: UUID, balance: Decimal, note: str
    ) -> AccountOutput:
        with self._uow:
            account = require_account(self._accounts, user_id, account_id, lock=True)
            previous = account.balance
            account.balance = balance
            self._accounts.save(account)
            self._transactions.add(
                Transaction(
                    user_id=user_id,
                    account_id=account.id,
                    kind=TransactionKind.ADJUSTMENT,
                    amount=balance,
                    description=f"Conciliación: {note} (saldo anterior {previous})",
                    effective_date=date.today(),
                )
            )
            self._uow.commit()
        return AccountOutput.from_entity(account)
