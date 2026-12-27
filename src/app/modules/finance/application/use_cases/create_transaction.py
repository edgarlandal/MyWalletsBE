from uuid import UUID

from app.modules.finance.application.dtos import CreateTransactionInput, TransactionOutput
from app.modules.finance.application.services import require_account
from app.modules.finance.domain.entities import Transaction, TransactionKind
from app.modules.finance.domain.repositories import AccountRepository, TransactionRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork


class CreateTransactionUseCase:
    """Registra un movimiento manual y actualiza el saldo de la cuenta."""

    def __init__(
        self,
        accounts: AccountRepository,
        transactions: TransactionRepository,
        uow: AbstractUnitOfWork,
    ) -> None:
        self._accounts = accounts
        self._transactions = transactions
        self._uow = uow

    def execute(self, user_id: UUID, data: CreateTransactionInput) -> TransactionOutput:
        with self._uow:
            account = require_account(self._accounts, user_id, data.account_id, lock=True)
            account.ensure_active("No se pueden registrar movimientos en una cuenta archivada")
            transaction = Transaction(
                user_id=user_id,
                account_id=account.id,
                kind=TransactionKind(data.kind),
                amount=data.amount,
                description=data.description,
                category=data.category,
                effective_date=data.effective_date,
            )
            account.apply(transaction)
            self._accounts.save(account)
            self._transactions.add(transaction)
            self._uow.commit()
        return TransactionOutput.from_entity(transaction)
