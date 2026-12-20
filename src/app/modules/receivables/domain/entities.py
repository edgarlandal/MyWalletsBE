from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.modules.receivables.domain.exceptions import ReceivableValidationError


@dataclass(slots=True)
class Receivable:
    """Lo que una persona o cosa le debe al usuario."""

    user_id: UUID
    debtor: str
    reason: str | None
    amount: Decimal
    paid_amount: Decimal = Decimal("0")
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def remaining(self) -> Decimal:
        return self.amount - self.paid_amount

    @property
    def settled(self) -> bool:
        return self.remaining <= 0

    def register_payment(self, amount: Decimal) -> None:
        if amount <= 0:
            raise ReceivableValidationError("El abono debe ser mayor a 0")
        if amount > self.remaining:
            raise ReceivableValidationError(f"El abono excede lo pendiente: {self.remaining}")
        self.paid_amount += amount
