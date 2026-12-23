from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from app.modules.finance.domain.entities import Account, Transaction

# Misma precisión que las columnas Numeric, para responder igual que un valor releído de la DB.
MONEY_PLACES = Decimal("0.01")
RATE_PLACES = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class CreateAccountInput:
    name: str
    product_type: str
    opening_balance: Decimal
    annual_rate: Decimal
    rate_type: str


@dataclass(frozen=True, slots=True)
class ListTransactionsQuery:
    from_date: date | None
    to_date: date | None
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class UpdateAccountInput:
    """None significa 'sin cambio'; el schema HTTP rechaza null explícito."""

    name: str | None = None
    product_type: str | None = None
    annual_rate: Decimal | None = None
    rate_type: str | None = None
    is_archived: bool | None = None


@dataclass(frozen=True, slots=True)
class CreateTransactionInput:
    account_id: UUID
    kind: str
    amount: Decimal
    description: str
    category: str | None
    effective_date: date


@dataclass(frozen=True, slots=True)
class LiabilityPaymentInput:
    user_id: UUID
    account_id: UUID
    amount: Decimal
    paid_on: date
    debt_name: str


@dataclass(frozen=True, slots=True)
class AccountOutput:
    id: UUID
    name: str
    product_type: str
    currency: str
    balance: Decimal
    annual_rate: Decimal
    rate_type: str
    is_archived: bool

    @classmethod
    def from_entity(cls, account: Account) -> "AccountOutput":
        return cls(
            id=account.id,
            name=account.name,
            product_type=account.product_type,
            currency=account.currency,
            balance=account.balance.quantize(MONEY_PLACES),
            annual_rate=account.annual_rate.quantize(RATE_PLACES),
            rate_type=account.rate_type,
            is_archived=account.is_archived,
        )


@dataclass(frozen=True, slots=True)
class TransactionOutput:
    id: UUID
    account_id: UUID
    kind: str
    amount: Decimal
    description: str
    category: str | None
    effective_date: date
    created_at: datetime

    @classmethod
    def from_entity(cls, transaction: Transaction) -> "TransactionOutput":
        return cls(
            id=transaction.id,
            account_id=transaction.account_id,
            kind=str(transaction.kind),
            amount=transaction.amount.quantize(MONEY_PLACES),
            description=transaction.description,
            category=transaction.category,
            effective_date=transaction.effective_date,
            created_at=transaction.created_at,
        )


@dataclass(frozen=True, slots=True)
class YieldOutput:
    account_id: UUID
    balance_base: Decimal
    annual_rate: Decimal
    rate_type: str
    period_days: int
    estimated_yield: Decimal


@dataclass(frozen=True, slots=True)
class DashboardOutput:
    currency: str
    account_count: int
    cash_balance: Decimal
    estimated_daily_yield: Decimal
