from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FIRST_PRINTABLE_CODEPOINT = 32
# La nota se guarda en una descripción de 240 junto con "Conciliación:" y el saldo anterior.
MAX_ADJUSTMENT_NOTE_LENGTH = 189


def clean_text(value: str) -> str:
    normalized = value.strip()
    if not normalized or any(ord(char) < FIRST_PRINTABLE_CODEPOINT for char in normalized):
        raise ValueError("El valor debe contener texto válido")
    return normalized


class AccountCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    product_type: str = Field(default="checking", max_length=40)
    opening_balance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    annual_rate: Decimal = Field(default=Decimal("0"), ge=0, le=1, max_digits=10, decimal_places=6)
    rate_type: Literal["nominal", "effective"] = "nominal"

    @field_validator("name", "product_type")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        return clean_text(value)


class AccountUpdateRequest(BaseModel):
    """Editable account fields; balance changes use the reconciliation endpoint."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    product_type: str | None = Field(default=None, min_length=1, max_length=40)
    annual_rate: Decimal | None = Field(default=None, ge=0, le=1, max_digits=10, decimal_places=6)
    rate_type: Literal["nominal", "effective"] | None = None
    is_archived: bool | None = None

    @field_validator("name", "product_type")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return clean_text(value)

    @model_validator(mode="after")
    def validate_patch(self) -> "AccountUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Debe indicar al menos un campo para actualizar")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Los campos enviados no pueden ser null")
        return self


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


class BalanceAdjustmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    balance: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    note: str = Field(min_length=1, max_length=MAX_ADJUSTMENT_NOTE_LENGTH)


class TransactionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: UUID
    # Los ajustes van por balance-adjustments, que exige motivo y guarda el saldo anterior.
    kind: Literal["income", "expense", "interest", "fee"]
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


class DashboardResponse(BaseModel):
    currency: str
    account_count: str
    cash_balance: str
    estimated_daily_yield: str
