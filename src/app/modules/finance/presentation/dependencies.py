from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.finance.application.use_cases.adjust_account_balance import (
    AdjustAccountBalanceUseCase,
)
from app.modules.finance.application.use_cases.create_account import CreateAccountUseCase
from app.modules.finance.application.use_cases.create_transaction import (
    CreateTransactionUseCase,
)
from app.modules.finance.application.use_cases.get_account_yield import GetAccountYieldUseCase
from app.modules.finance.application.use_cases.get_dashboard_summary import (
    GetDashboardSummaryUseCase,
)
from app.modules.finance.application.use_cases.list_accounts import ListAccountsUseCase
from app.modules.finance.application.use_cases.list_transactions import ListTransactionsUseCase
from app.modules.finance.application.use_cases.update_account import UpdateAccountUseCase
from app.modules.finance.infrastructure.repositories import (
    SqlAlchemyAccountRepository,
    SqlAlchemyTransactionRepository,
)
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]


def get_list_accounts(session: SessionDep) -> ListAccountsUseCase:
    return ListAccountsUseCase(SqlAlchemyAccountRepository(session))


def get_create_account(session: SessionDep) -> CreateAccountUseCase:
    return CreateAccountUseCase(SqlAlchemyAccountRepository(session), SqlAlchemyUnitOfWork(session))


def get_update_account(session: SessionDep) -> UpdateAccountUseCase:
    return UpdateAccountUseCase(SqlAlchemyAccountRepository(session), SqlAlchemyUnitOfWork(session))


def get_account_yield(session: SessionDep) -> GetAccountYieldUseCase:
    return GetAccountYieldUseCase(SqlAlchemyAccountRepository(session))


def get_adjust_balance(session: SessionDep) -> AdjustAccountBalanceUseCase:
    return AdjustAccountBalanceUseCase(
        SqlAlchemyAccountRepository(session),
        SqlAlchemyTransactionRepository(session),
        SqlAlchemyUnitOfWork(session),
    )


def get_list_transactions(session: SessionDep) -> ListTransactionsUseCase:
    return ListTransactionsUseCase(SqlAlchemyTransactionRepository(session))


def get_create_transaction(session: SessionDep) -> CreateTransactionUseCase:
    return CreateTransactionUseCase(
        SqlAlchemyAccountRepository(session),
        SqlAlchemyTransactionRepository(session),
        SqlAlchemyUnitOfWork(session),
    )


def get_dashboard_summary(session: SessionDep) -> GetDashboardSummaryUseCase:
    return GetDashboardSummaryUseCase(SqlAlchemyAccountRepository(session))


ListAccountsDep = Annotated[ListAccountsUseCase, Depends(get_list_accounts)]
CreateAccountDep = Annotated[CreateAccountUseCase, Depends(get_create_account)]
UpdateAccountDep = Annotated[UpdateAccountUseCase, Depends(get_update_account)]
GetAccountYieldDep = Annotated[GetAccountYieldUseCase, Depends(get_account_yield)]
AdjustBalanceDep = Annotated[AdjustAccountBalanceUseCase, Depends(get_adjust_balance)]
ListTransactionsDep = Annotated[ListTransactionsUseCase, Depends(get_list_transactions)]
CreateTransactionDep = Annotated[CreateTransactionUseCase, Depends(get_create_transaction)]
GetDashboardSummaryDep = Annotated[GetDashboardSummaryUseCase, Depends(get_dashboard_summary)]
