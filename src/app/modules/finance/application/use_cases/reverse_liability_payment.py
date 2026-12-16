from app.modules.finance.application.dtos import LiabilityPaymentInput
from app.modules.finance.application.services import require_account
from app.modules.finance.domain.entities import Transaction, TransactionKind
from app.modules.finance.domain.repositories import AccountRepository, TransactionRepository


class ReverseLiabilityPaymentUseCase:
    """Devuelve fondos a la cuenta al anular un pago de deuda. No hace commit."""

    def __init__(self, accounts: AccountRepository, transactions: TransactionRepository) -> None:
        self._accounts = accounts
        self._transactions = transactions

    def execute(self, data: LiabilityPaymentInput) -> None:
        account = require_account(
            self._accounts,
            data.user_id,
            data.account_id,
            lock=True,
            message="La cuenta de origen no existe",
        )
        account.deposit(data.amount)
        self._accounts.save(account)
        self._transactions.add(
            Transaction(
                user_id=data.user_id,
                account_id=data.account_id,
                kind=TransactionKind.DEBT_PAYMENT_REVERSAL,
                amount=data.amount,
                description=f"Reverso de pago de deuda: {data.debt_name}",
                effective_date=data.paid_on,
            )
        )
