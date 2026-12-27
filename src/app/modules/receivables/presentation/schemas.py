from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

CENT = Decimal("0.01")
Money = Annotated[
    Decimal, PlainSerializer(lambda v: str(v.quantize(CENT, ROUND_HALF_UP)), return_type=str)
]
Amount = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ReceivableCreateRequest(_Request):
    debtor: str = Field(min_length=1, max_length=120)
    reason: str | None = Field(default=None, max_length=255)
    amount: Amount


class ReceivablePaymentRequest(_Request):
    amount: Amount


class ReceivableResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    debtor: str
    reason: str | None
    amount: Money
    paid_amount: Money
    remaining: Money
    settled: bool


class ReceivableListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[ReceivableResponse]
    total_pending: Money
