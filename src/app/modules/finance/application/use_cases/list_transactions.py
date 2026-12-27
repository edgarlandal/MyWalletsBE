from uuid import UUID

from app.modules.finance.application.dtos import ListTransactionsQuery, TransactionOutput
from app.modules.finance.domain.repositories import TransactionFilter, TransactionRepository


class ListTransactionsUseCase:
    """Lista movimientos vigentes del usuario, los más recientes primero."""

    def __init__(self, transactions: TransactionRepository) -> None:
        self._transactions = transactions

    def execute(self, user_id: UUID, query: ListTransactionsQuery) -> list[TransactionOutput]:
        filters = TransactionFilter(query.from_date, query.to_date, query.limit, query.offset)
        return [TransactionOutput.from_entity(t) for t in self._transactions.list(user_id, filters)]
