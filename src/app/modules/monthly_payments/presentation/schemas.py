import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
CENT = Decimal("0.01")


def _parse_month(value: object) -> object:
    """Acepta solo ``YYYY-MM`` y lo convierte al día 1 de ese mes."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not MONTH_PATTERN.fullmatch(value):
        raise ValueError("El mes debe tener formato YYYY-MM")
    return f"{value}-01"


Month = Annotated[
    date,
    BeforeValidator(_parse_month),
    PlainSerializer(lambda v: v.strftime("%Y-%m"), return_type=str),
]
Money = Annotated[
    Decimal, PlainSerializer(lambda v: str(v.quantize(CENT, ROUND_HALF_UP)), return_type=str)
]
Amount = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
Description = Annotated[str, Field(min_length=1, max_length=120)]
Term = Annotated[int, Field(ge=1, le=120)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ManualRow(_Request):
    month: Month
    amount: Amount


class ManualPlanCreateRequest(_Request):
    debt_id: UUID
    description: Description
    installments: list[ManualRow] = Field(min_length=1, max_length=120)


class PurchasePlanCreateRequest(_Request):
    debt_id: UUID
    description: Description
    total: Amount
    term_months: Term
    purchase_date: date
    annual_rate: Decimal = Field(default=Decimal("0"), ge=0, le=500, decimal_places=4)
    method: Literal["french", "flat"] | None = None
    first_month: Month | None = None


class DeferralPlanCreateRequest(_Request):
    debt_id: UUID
    description: Description
    principal: Amount
    term_months: Term
    charge_type: Literal["amount", "percent"]
    charge_value: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    first_month: Month | None = None


class InstallmentUpdateRequest(_Request):
    amount: Amount
    month: Month


class InstallmentPaymentRequest(_Request):
    paid_on: date
    amount: Amount | None = None
    source_account_id: UUID | None = None


class MonthPaymentRequest(_Request):
    paid_on: date
    source_account_id: UUID | None = None


class InstallmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    month: Month
    amount: Money
    paid_amount: Money
    overpaid_amount: Money
    status: str
    paid_on: date | None
    source_account_id: UUID | None


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    debt_id: UUID
    kind: str
    description: str
    principal: Money
    charge: Money
    total_to_pay: Money
    term_months: int
    monthly_share: Money
    purchase_date: date | None
    annual_rate: Decimal | None
    method: str | None
    charge_type: str | None
    charge_value: Decimal | None
    status: str
    installments: list[InstallmentResponse]


class CalendarEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_id: UUID
    description: str
    installment: InstallmentResponse


class CalendarDebtResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    debt_id: UUID
    debt_name: str
    total: Money
    paid: Money
    entries: list[CalendarEntryResponse]


class CalendarMonthResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    month: Month
    total: Money
    paid: Money
    pending: Money
    debts: list[CalendarDebtResponse]
