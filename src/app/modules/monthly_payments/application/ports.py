"""Puertos hacia Deudas, Mi dinero y el reloj; los adaptadores viven en infrastructure."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DebtSnapshot:
    id: UUID
    name: str
    total_debt: Decimal
    monthly_payment: Decimal
    credit_total: Decimal | None


class DebtGateway(Protocol):
    def get_for_update(self, user_id: UUID, debt_id: UUID) -> DebtSnapshot: ...

    def set_total_debt(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None: ...

    def set_monthly_payment(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None: ...

    def names(self, user_id: UUID) -> dict[UUID, str]: ...


class AccountGateway(Protocol):
    def withdraw(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None: ...

    def deposit(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None: ...


class Clock(Protocol):
    def today(self) -> date: ...
