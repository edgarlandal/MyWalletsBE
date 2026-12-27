from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.modules.receivables.domain.entities import Receivable


@dataclass(frozen=True, slots=True)
class CreateReceivableInput:
    user_id: UUID
    debtor: str
    reason: str | None
    amount: Decimal


@dataclass(frozen=True, slots=True)
class ReceivableListOutput:
    items: list[Receivable]
    total_pending: Decimal
