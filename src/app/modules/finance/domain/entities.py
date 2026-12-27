from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from app.modules.finance.domain.exceptions import (
    AccountArchivedError,
    InsufficientFundsError,
    InvalidYieldPeriodError,
)

CENT = Decimal("0.01")
DAYS_PER_YEAR = Decimal(365)
MAX_YIELD_DAYS = 366


class TransactionKind(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"
    INTEREST = "interest"
    FEE = "fee"
    ADJUSTMENT = "adjustment"
    DEBT_PAYMENT = "debt_payment"
    DEBT_PAYMENT_REVERSAL = "debt_payment_reversal"


CREDIT_KINDS = {TransactionKind.INCOME, TransactionKind.INTEREST}
DEBIT_KINDS = {TransactionKind.EXPENSE, TransactionKind.FEE}


@dataclass(slots=True)
class Transaction:
    user_id: UUID
    account_id: UUID
    kind: TransactionKind
    amount: Decimal
    description: str
    effective_date: date
    category: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    voided_at: datetime | None = None


@dataclass(slots=True)
class Account:
    user_id: UUID
    name: str
    product_type: str = "checking"
    currency: str = "MXN"
    balance: Decimal = Decimal("0")
    annual_rate: Decimal = Decimal("0")
    rate_type: str = "nominal"
    is_archived: bool = False
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def ensure_active(self, message: str) -> None:
        if self.is_archived:
            raise AccountArchivedError(message)

    def deposit(self, amount: Decimal) -> None:
        self.balance += amount

    def withdraw(self, amount: Decimal, message: str) -> None:
        if self.balance < amount:
            raise InsufficientFundsError(message)
        self.balance -= amount

    def apply(self, transaction: Transaction) -> None:
        """Aplica un movimiento manual; un ajuste fija el saldo sin inventar ingreso/gasto."""
        if transaction.kind in CREDIT_KINDS:
            self.deposit(transaction.amount)
        elif transaction.kind in DEBIT_KINDS:
            self.withdraw(
                transaction.amount,
                "Saldo insuficiente; registre un saldo conciliado antes de continuar",
            )
        else:
            self.balance = transaction.amount

    def estimate_yield(self, days: int) -> Decimal:
        if days < 1 or days > MAX_YIELD_DAYS:
            raise InvalidYieldPeriodError
        balance = Decimal(self.balance)
        rate = Decimal(self.annual_rate)
        fraction = Decimal(days) / DAYS_PER_YEAR
        if self.rate_type == "effective":
            result = balance * ((Decimal(1) + rate) ** fraction) - balance
        else:
            result = balance * rate * fraction
        return result.quantize(CENT, rounding=ROUND_HALF_UP)
