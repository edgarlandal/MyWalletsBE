"""Adaptadores de los puertos hacia Deudas y Mi dinero, vía sus public_api.

Corren en la misma Session que el repositorio: el Unit of Work del caso de uso
hace un único commit o rollback para todo.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.finance import public_api as finance
from app.modules.liabilities import public_api as liabilities
from app.modules.monthly_payments.application.ports import DebtSnapshot
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
    MonthlyPaymentValidationError,
)


def _snapshot(account: liabilities.AccountSnapshot) -> DebtSnapshot:
    return DebtSnapshot(
        id=account.id,
        name=account.name,
        total_debt=account.total_debt,
        monthly_payment=account.monthly_payment,
        credit_total=account.credit_total,
    )


class SqlAlchemyDebtGateway:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_for_update(self, user_id: UUID, debt_id: UUID) -> DebtSnapshot:
        try:
            return _snapshot(liabilities.get_for_update(self._session, user_id, debt_id))
        except liabilities.AccountNotFoundError as exc:
            raise MonthlyPaymentNotFoundError("La deuda no existe") from exc

    def set_total_debt(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None:
        try:
            liabilities.set_total_debt(self._session, user_id, debt_id, value)
        except liabilities.AccountNotFoundError as exc:
            raise MonthlyPaymentNotFoundError("La deuda no existe") from exc
        except liabilities.CreditLimitExceededError as exc:
            raise MonthlyPaymentConflictError(
                f"Crédito disponible insuficiente: {exc.available_credit}"
            ) from exc
        except ValueError as exc:
            raise MonthlyPaymentValidationError(str(exc)) from exc

    def set_monthly_payment(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None:
        try:
            liabilities.set_monthly_payment(self._session, user_id, debt_id, value)
        except liabilities.AccountNotFoundError as exc:
            raise MonthlyPaymentNotFoundError("La deuda no existe") from exc
        except liabilities.MonthlyPaymentExceedsDebtError as exc:
            raise MonthlyPaymentValidationError(str(exc)) from exc

    def names(self, user_id: UUID) -> dict[UUID, str]:
        return liabilities.list_debt_names(self._session, user_id)


class SqlAlchemyAccountGateway:
    def __init__(self, session: Session) -> None:
        self._session = session

    def withdraw(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None:
        finance.record_liability_payment(self._session, user_id, account_id, amount, paid_on, label)

    def deposit(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None:
        finance.reverse_liability_payment(
            self._session, user_id, account_id, amount, paid_on, label
        )
