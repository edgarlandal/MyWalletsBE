from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    product_type: str = Field(default="checking", max_length=40)
    opening_balance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    annual_rate: Decimal = Field(default=Decimal("0"), ge=0, le=1, max_digits=10, decimal_places=6)
    rate_type: Literal["nominal", "effective"] = "nominal"


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    product_type: str
    currency: str
    balance: Decimal
    annual_rate: Decimal
    rate_type: str
    is_archived: bool


class BalanceAdjustment(BaseModel):
    balance: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    note: str = Field(min_length=1, max_length=240)


class TransactionCreate(BaseModel):
    account_id: UUID
    kind: Literal["income", "expense", "interest", "fee", "adjustment"]
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    description: str = Field(min_length=1, max_length=240)
    category: str | None = Field(default=None, max_length=80)
    effective_date: date = Field(default_factory=date.today)


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    account_id: UUID
    kind: str
    amount: Decimal
    description: str
    category: str | None
    effective_date: date
    created_at: datetime


class YieldResponse(BaseModel):
    account_id: UUID
    balance_base: Decimal
    annual_rate: Decimal
    rate_type: str
    period_days: int
    estimated_yield: Decimal
    disclaimer: str = "Estimación informativa, no representa un abono confirmado."
