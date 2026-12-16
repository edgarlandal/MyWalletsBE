"""Único punto de acceso a finance para otros módulos.

Las operaciones no hacen commit: corren dentro de la transacción del llamador.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.finance.application.dtos import LiabilityPaymentInput
from app.modules.finance.application.use_cases.record_liability_payment import (
    RecordLiabilityPaymentUseCase,
)
from app.modules.finance.application.use_cases.reverse_liability_payment import (
    ReverseLiabilityPaymentUseCase,
)
from app.modules.finance.infrastructure.repositories import (
    SqlAlchemyAccountRepository,
    SqlAlchemyTransactionRepository,
)


def record_liability_payment(  # noqa: PLR0917  # firma posicional usada por liabilities
    db: Session, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, debt_name: str
) -> None:
    """Debita atómicamente una cuenta propia y registra el pago de deuda."""
    RecordLiabilityPaymentUseCase(
        SqlAlchemyAccountRepository(db), SqlAlchemyTransactionRepository(db)
    ).execute(LiabilityPaymentInput(user_id, account_id, amount, paid_on, debt_name))


def reverse_liability_payment(  # noqa: PLR0917  # firma posicional usada por liabilities
    db: Session, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, debt_name: str
) -> None:
    """Devuelve fondos a la cuenta tras anular un pago de deuda."""
    ReverseLiabilityPaymentUseCase(
        SqlAlchemyAccountRepository(db), SqlAlchemyTransactionRepository(db)
    ).execute(LiabilityPaymentInput(user_id, account_id, amount, paid_on, debt_name))
