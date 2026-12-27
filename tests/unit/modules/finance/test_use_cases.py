from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from tests.fakes import FakeUnitOfWork

from app.modules.finance.application.dtos import (
    CreateAccountInput,
    CreateTransactionInput,
    LiabilityPaymentInput,
    ListTransactionsQuery,
    UpdateAccountInput,
)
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
from app.modules.finance.application.use_cases.record_liability_payment import (
    RecordLiabilityPaymentUseCase,
)
from app.modules.finance.application.use_cases.reverse_liability_payment import (
    ReverseLiabilityPaymentUseCase,
)
from app.modules.finance.application.use_cases.update_account import UpdateAccountUseCase
from app.modules.finance.domain.entities import Account, Transaction, TransactionKind
from app.modules.finance.domain.exceptions import (
    AccountArchivedError,
    AccountNotFoundError,
    InsufficientFundsError,
)
from app.modules.finance.domain.repositories import (
    AccountRepository,
    TransactionFilter,
    TransactionRepository,
)

USER_ID = uuid4()


class InMemoryAccounts(AccountRepository):
    def __init__(self, *accounts: Account) -> None:
        self.items = {a.id: a for a in accounts}
        self.locks: list[bool] = []

    def get(self, user_id: UUID, account_id: UUID, lock: bool = False) -> Account | None:
        self.locks.append(lock)
        account = self.items.get(account_id)
        return account if account and account.user_id == user_id else None

    def list(self, user_id: UUID, only_active: bool = False) -> list[Account]:
        return [
            a
            for a in self.items.values()
            if a.user_id == user_id and not (only_active and a.is_archived)
        ]

    def add(self, account: Account) -> None:
        self.items[account.id] = account

    def save(self, account: Account) -> None:
        self.items[account.id] = account


class InMemoryTransactions(TransactionRepository):
    def __init__(self) -> None:
        self.items: list[Transaction] = []

    def add(self, transaction: Transaction) -> None:
        self.items.append(transaction)

    def list(self, user_id: UUID, filters: TransactionFilter) -> list[Transaction]:
        found = [t for t in self.items if t.user_id == user_id]
        return found[filters.offset : filters.offset + filters.limit]


def account(**overrides: object) -> Account:
    values: dict[str, object] = {"user_id": USER_ID, "name": "Nómina", "balance": Decimal("500")}
    values.update(overrides)
    return Account(**values)  # type: ignore[arg-type]  # overrides de prueba


def payment(target: Account, amount: str = "200") -> LiabilityPaymentInput:
    return LiabilityPaymentInput(USER_ID, target.id, Decimal(amount), date(2026, 1, 5), "NU")


def test_create_account_persists_and_commits() -> None:
    accounts, uow = InMemoryAccounts(), FakeUnitOfWork()
    data = CreateAccountInput("Ahorro", "savings", Decimal("100"), Decimal("0.1"), "nominal")

    result = CreateAccountUseCase(accounts, uow).execute(USER_ID, data)

    assert accounts.items[result.id].balance == Decimal("100")
    assert uow.commits == 1


def test_update_account_only_changes_given_fields() -> None:
    target = account()
    accounts, uow = InMemoryAccounts(target), FakeUnitOfWork()

    result = UpdateAccountUseCase(accounts, uow).execute(
        USER_ID, target.id, UpdateAccountInput(name="Nueva", is_archived=True)
    )

    assert (result.name, result.is_archived, result.product_type) == ("Nueva", True, "checking")
    # Guardar reescribe toda la cuenta: sin bloqueo podría pisar un saldo recién cambiado.
    assert accounts.locks == [True]
    assert uow.commits == 1


def test_update_account_other_user_raises_not_found() -> None:
    target = account(user_id=uuid4())

    with pytest.raises(AccountNotFoundError):
        UpdateAccountUseCase(InMemoryAccounts(target), FakeUnitOfWork()).execute(
            USER_ID, target.id, UpdateAccountInput(name="x")
        )


def test_list_accounts_returns_only_users_accounts() -> None:
    mine = account()
    accounts = InMemoryAccounts(mine, account(user_id=uuid4()))

    assert [a.id for a in ListAccountsUseCase(accounts).execute(USER_ID)] == [mine.id]


def test_get_account_yield_returns_estimate() -> None:
    target = account(balance=Decimal("36500"), annual_rate=Decimal("0.10"))

    result = GetAccountYieldUseCase(InMemoryAccounts(target)).execute(USER_ID, target.id, 1)

    assert result.estimated_yield == Decimal("10.00")


def test_adjust_balance_sets_balance_and_records_adjustment() -> None:
    target = account()
    transactions, uow = InMemoryTransactions(), FakeUnitOfWork()

    result = AdjustAccountBalanceUseCase(InMemoryAccounts(target), transactions, uow).execute(
        USER_ID, target.id, Decimal("750"), "estado de cuenta"
    )

    assert result.balance == Decimal("750")
    assert transactions.items[0].kind is TransactionKind.ADJUSTMENT
    assert "saldo anterior 500" in transactions.items[0].description


def test_create_transaction_expense_debits_account() -> None:
    target = account()
    transactions, uow = InMemoryTransactions(), FakeUnitOfWork()
    data = CreateTransactionInput(target.id, "expense", Decimal("50"), "Café", None, date.today())

    CreateTransactionUseCase(InMemoryAccounts(target), transactions, uow).execute(USER_ID, data)

    assert target.balance == Decimal("450")
    assert len(transactions.items) == 1
    assert uow.commits == 1


def test_create_transaction_archived_account_raises() -> None:
    target = account(is_archived=True)
    data = CreateTransactionInput(target.id, "income", Decimal("50"), "x", None, date.today())

    with pytest.raises(AccountArchivedError):
        CreateTransactionUseCase(
            InMemoryAccounts(target), InMemoryTransactions(), FakeUnitOfWork()
        ).execute(USER_ID, data)


def test_list_transactions_applies_pagination() -> None:
    transactions = InMemoryTransactions()
    target = account()
    for _ in range(3):
        transactions.add(
            Transaction(USER_ID, target.id, TransactionKind.INCOME, Decimal(1), "x", date.today())
        )

    result = ListTransactionsUseCase(transactions).execute(
        USER_ID, ListTransactionsQuery(None, None, limit=2, offset=0)
    )

    assert len(result) == 2


def test_dashboard_summary_ignores_archived_accounts() -> None:
    accounts = InMemoryAccounts(
        account(balance=Decimal("100")), account(balance=Decimal("900"), is_archived=True)
    )

    summary = GetDashboardSummaryUseCase(accounts).execute(USER_ID)

    assert (summary.account_count, summary.cash_balance) == (1, Decimal("100"))


def test_record_liability_payment_debits_without_commit() -> None:
    target = account()
    transactions = InMemoryTransactions()

    RecordLiabilityPaymentUseCase(InMemoryAccounts(target), transactions).execute(payment(target))

    assert target.balance == Decimal("300")
    assert transactions.items[0].kind is TransactionKind.DEBT_PAYMENT


def test_record_liability_payment_insufficient_funds_raises() -> None:
    target = account()

    with pytest.raises(InsufficientFundsError):
        RecordLiabilityPaymentUseCase(InMemoryAccounts(target), InMemoryTransactions()).execute(
            payment(target, "501")
        )


def test_reverse_liability_payment_restores_funds() -> None:
    target = account(is_archived=True)
    transactions = InMemoryTransactions()

    ReverseLiabilityPaymentUseCase(InMemoryAccounts(target), transactions).execute(payment(target))

    assert target.balance == Decimal("700")
    assert transactions.items[0].kind is TransactionKind.DEBT_PAYMENT_REVERSAL
