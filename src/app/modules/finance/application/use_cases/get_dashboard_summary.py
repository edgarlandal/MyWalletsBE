from decimal import Decimal
from uuid import UUID

from app.modules.finance.application.dtos import DashboardOutput
from app.modules.finance.domain.repositories import AccountRepository


class GetDashboardSummaryUseCase:
    """Resume saldo en efectivo y rendimiento diario de las cuentas activas."""

    def __init__(self, accounts: AccountRepository) -> None:
        self._accounts = accounts

    def execute(self, user_id: UUID) -> DashboardOutput:
        accounts = self._accounts.list(user_id, only_active=True)
        return DashboardOutput(
            currency="MXN",
            account_count=len(accounts),
            cash_balance=sum((a.balance for a in accounts), start=Decimal(0)),
            estimated_daily_yield=sum((a.estimate_yield(1) for a in accounts), start=Decimal(0)),
        )
