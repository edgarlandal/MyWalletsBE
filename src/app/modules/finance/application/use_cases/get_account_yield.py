from uuid import UUID

from app.modules.finance.application.dtos import YieldOutput
from app.modules.finance.application.services import require_account
from app.modules.finance.domain.repositories import AccountRepository


class GetAccountYieldUseCase:
    """Estima el rendimiento de una cuenta para un periodo en días."""

    def __init__(self, accounts: AccountRepository) -> None:
        self._accounts = accounts

    def execute(self, user_id: UUID, account_id: UUID, days: int) -> YieldOutput:
        account = require_account(self._accounts, user_id, account_id)
        return YieldOutput(
            account_id=account.id,
            balance_base=account.balance,
            annual_rate=account.annual_rate,
            rate_type=account.rate_type,
            period_days=days,
            estimated_yield=account.estimate_yield(days),
        )
