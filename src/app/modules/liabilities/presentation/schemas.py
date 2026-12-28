from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

DebtKindInput = Literal["credit_card", "personal_loan", "auto_loan", "mortgage", "other"]
LoanKindInput = Literal["personal_loan", "auto_loan", "mortgage", "other"]
RateUnitInput = Literal["annual", "monthly", "daily"]
RateTypeInput = Literal["nominal", "effective"]

LAST_FOUR_LENGTH = 4
FIRST_PRINTABLE_CODEPOINT = 32
MAX_OFFSET_DAYS = 31
# La amortización suma hasta 600 meses y date termina en el año 9999.
MAX_NEXT_DUE_DATE = date(9949, 12, 31)


class DebtCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    kind: DebtKindInput
    revolving: bool | None = None
    issuer_name: str | None = Field(default=None, max_length=120)
    last_four_digits: str | None = None
    currency: Literal["MXN"] = "MXN"
    credit_limit: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)
    original_amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    current_balance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    credit_balance: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    timezone: str = Field(default="America/Mexico_City", max_length=64)
    ordinary_rate: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=8)
    ordinary_rate_unit: RateUnitInput | None = None
    ordinary_rate_type: RateTypeInput | None = None
    ordinary_rate_valid_from: date | None = None
    late_rate: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=8)
    late_rate_unit: RateUnitInput | None = None
    late_rate_type: RateTypeInput | None = None
    late_rate_valid_from: date | None = None
    cat: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=8)
    term_months: int | None = Field(default=None, gt=0, le=600)
    amortization_method: Literal["fixed_payment", "straight_line"] | None = None
    monthly_payment: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=2)
    payments_made: int = Field(default=0, ge=0)
    start_date: date | None = None
    next_due_date: date | None = Field(default=None, le=MAX_NEXT_DUE_DATE)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(character) < FIRST_PRINTABLE_CODEPOINT for character in value):
            raise ValueError("El nombre debe ser texto válido")
        return value

    @field_validator("last_four_digits")
    @classmethod
    def validate_last_four(cls, value: str | None) -> str | None:
        if value is not None and (len(value) != LAST_FOUR_LENGTH or not value.isdigit()):
            raise ValueError("Los últimos dígitos deben ser exactamente cuatro números")
        return value

    @model_validator(mode="after")
    def validate_product(self) -> "DebtCreateRequest":
        is_card = self.kind == "credit_card"
        if is_card != (self.credit_limit is not None):
            raise ValueError("Las tarjetas requieren límite y los préstamos no deben capturarlo")
        if (self.statement_day is None) != (self.due_day is None):
            raise ValueError("El día de corte y el día de pago deben capturarse juntos")
        if self.ordinary_rate is None and any(
            value is not None
            for value in (
                self.ordinary_rate_unit,
                self.ordinary_rate_type,
                self.ordinary_rate_valid_from,
            )
        ):
            raise ValueError("Captura valor, unidad, tipo y vigencia de la tasa ordinaria juntos")
        if self.ordinary_rate is not None and any(
            value is None
            for value in (
                self.ordinary_rate_unit,
                self.ordinary_rate_type,
                self.ordinary_rate_valid_from,
            )
        ):
            raise ValueError("La tasa ordinaria requiere unidad, tipo y vigencia")
        if self.late_rate is None and any(
            value is not None
            for value in (self.late_rate_unit, self.late_rate_type, self.late_rate_valid_from)
        ):
            raise ValueError("Captura valor, unidad, tipo y vigencia de la tasa moratoria juntos")
        if self.late_rate is not None and any(
            value is None
            for value in (self.late_rate_unit, self.late_rate_type, self.late_rate_valid_from)
        ):
            raise ValueError("La tasa moratoria requiere unidad, tipo y vigencia")
        return self


class CardCreateRequest(DebtCreateRequest):
    """Alta de tarjeta de crédito: el tipo es fijo."""

    kind: Literal["credit_card"] = "credit_card"


class LoanCreateRequest(DebtCreateRequest):
    """Alta de préstamo o deuda no revolvente."""

    kind: LoanKindInput


class DebtUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    issuer_name: str | None = Field(default=None, max_length=120)
    last_four_digits: str | None = None
    credit_limit: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)
    original_amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    current_balance: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    monthly_payment: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    statement_day: int | None = Field(default=None, ge=1, le=31)
    due_day: int | None = Field(default=None, ge=1, le=31)
    next_due_date: date | None = Field(default=None, le=MAX_NEXT_DUE_DATE)
    notes: str | None = Field(default=None, max_length=1000)
    ordinary_rate: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=8)
    ordinary_rate_unit: RateUnitInput | None = None
    ordinary_rate_type: RateTypeInput | None = None
    ordinary_rate_valid_from: date | None = None
    term_months: int | None = Field(default=None, gt=0, le=600)
    amortization_method: Literal["fixed_payment", "straight_line"] | None = None
    status: Literal["active", "settled"] | None = None
    expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def require_change(self) -> "DebtUpdateRequest":
        values = self.model_fields_set - {"expected_version"}
        if not values:
            raise ValueError("Indica al menos un campo para actualizar")
        for field in ("current_balance", "monthly_payment", "status"):
            if field in values and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser null")
        return self

    @field_validator("last_four_digits")
    @classmethod
    def validate_last_four(cls, value: str | None) -> str | None:
        if value is not None and (len(value) != LAST_FOUR_LENGTH or not value.isdigit()):
            raise ValueError("Los últimos dígitos deben ser exactamente cuatro números")
        return value


class StatementCaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement_balance: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    minimum_payment: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    no_interest_payment: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class PaymentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    paid_on: date
    source_account_id: UUID | None = None
    kind: Literal["regular", "extra"] = "regular"
    note: str | None = Field(default=None, max_length=500)


class PaymentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=2)
    paid_on: date | None = None
    source_account_id: UUID | None = None
    kind: Literal["regular", "extra"] | None = None
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reject_null_required_changes(self) -> "PaymentUpdateRequest":
        for field in ("amount", "paid_on", "kind"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser null")
        if not self.model_fields_set:
            raise ValueError("Indica al menos un campo para actualizar")
        return self


class PaymentVoidRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=240)


class CreditBalanceApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)


class ReminderSettingsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement_offsets: list[int] = Field(default_factory=lambda: [7, 3, 1, 0], max_length=8)
    due_offsets: list[int] = Field(default_factory=lambda: [7, 3, 1, 0], max_length=8)
    high_utilization_threshold: Decimal | None = Field(
        default=None, gt=0, le=1, max_digits=6, decimal_places=5
    )
    enabled: bool = True

    @field_validator("statement_offsets", "due_offsets")
    @classmethod
    def validate_offsets(cls, values: list[int]) -> list[int]:
        if any(value < 0 or value > MAX_OFFSET_DAYS for value in values) or len(set(values)) != len(
            values
        ):
            raise ValueError("Los días de anticipación deben ser únicos y estar entre 0 y 31")
        return values


class CycleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    statement_date: date
    due_date: date
    statement_balance: Decimal | None
    minimum_payment: Decimal | None
    no_interest_payment: Decimal | None
    total_paid: Decimal
    remaining_no_interest: Decimal | None
    overpaid_amount: Decimal
    status: str


class CycleListResponse(BaseModel):
    items: list[CycleResponse]


class IssuerResponse(BaseModel):
    id: str
    name: str


class DebtResponse(BaseModel):
    id: UUID
    name: str
    kind: str
    revolving: bool
    issuer: IssuerResponse | None
    last_four_digits: str | None
    currency: str
    credit_limit: Decimal | None
    original_amount: Decimal | None
    current_balance: Decimal
    monthly_payment: Decimal
    available_credit: Decimal | None
    credit_utilization: Decimal | None
    credit_balance: Decimal
    statement_day: int | None
    due_day: int | None
    next_statement_date: date | None
    next_due_date: date | None
    days_until_statement: int | None
    days_until_due: int | None
    current_cycle: CycleResponse | None
    overdue: bool
    overdue_cycles: list[CycleResponse]
    timezone: str
    ordinary_rate: Decimal | None
    ordinary_rate_unit: str | None
    ordinary_rate_type: str | None
    ordinary_rate_valid_from: date | None
    late_rate: Decimal | None
    late_rate_unit: str | None
    late_rate_type: str | None
    late_rate_valid_from: date | None
    cat: Decimal | None
    term_months: int | None
    amortization_method: str | None
    payments_made: int
    start_date: date | None
    status: str
    notes: str | None
    balance_origin: str = "manual"
    last_manually_updated_at: datetime
    created_at: datetime
    updated_at: datetime
    version: int


class DebtPageResponse(BaseModel):
    items: list[DebtResponse]
    next_cursor: str | None
    total: int


class PaymentCalendarResponse(BaseModel):
    statement_date: date | None
    due_date: date | None
    days_until_statement: int | None
    days_until_due: int | None


class ReminderSettingsResponse(BaseModel):
    debt_id: UUID
    statement_offsets: list[int]
    due_offsets: list[int]
    high_utilization_threshold: Decimal | None
    enabled: bool


class AmortizationRowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    due_date: date | None
    payment: Decimal
    principal: Decimal
    interest: Decimal
    remaining_balance: Decimal


class AmortizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[AmortizationRowResponse]
    missing: list[str]
    assumptions: list[str]


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: str
    debt_id: UUID
    cycle_id: UUID
    title: str
    message: str
    due_date: date
    status: str
    snoozed_until: date | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[NotificationResponse]


class GenerateNotificationsResponse(BaseModel):
    created: int


class NotificationSnoozeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snoozed_until: date


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    debt_id: UUID
    cycle_id: UUID
    amount: Decimal
    paid_on: date
    source_account_id: UUID | None
    installment_plan_id: UUID | None
    kind: str
    status: str
    overpayment_amount: Decimal
    note: str | None
    void_reason: str | None
    created_at: datetime


class PaymentListResponse(BaseModel):
    items: list[PaymentResponse]


CENT = Decimal("0.01")
RATIO_STEP = Decimal("0.0001")
# Montos con exactamente 2 decimales y proporciones con hasta 4, siempre como string JSON.
Money = Annotated[
    Decimal, PlainSerializer(lambda v: str(v.quantize(CENT, ROUND_HALF_UP)), return_type=str)
]
Ratio = Annotated[
    Decimal, PlainSerializer(lambda v: str(v.quantize(RATIO_STEP, ROUND_HALF_UP)), return_type=str)
]


class SummaryCountsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cards: int
    loans: int
    overdue: int
    missing_statement: int


class CardsSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_balance: Money
    total_credit_limit: Money
    available_credit: Money
    utilization: Ratio | None


class LoansSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_balance: Money
    monthly_payment_total: Money


class PeriodSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    window_end: date
    minimum_remaining_total: Money
    no_interest_remaining_total: Money
    loan_payments_total: Money


class NextDueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    debt_id: UUID
    name: str
    kind: str
    due_date: date
    days_until_due: int
    amount_due: Money
    minimum_remaining: Money | None


class UpcomingDueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    debt_id: UUID
    name: str
    kind: str
    due_date: date
    days_until_due: int
    minimum_remaining: Money | None
    no_interest_remaining: Money | None
    monthly_payment: Money | None
    cycle_status: str | None


class DebtsSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    currency: Literal["MXN"] = "MXN"
    as_of: date
    counts: SummaryCountsResponse
    total_balance: Money
    credit_balance_total: Money
    cards: CardsSummaryResponse
    loans: LoansSummaryResponse
    this_period: PeriodSummaryResponse
    next_due: NextDueResponse | None
    upcoming: list[UpcomingDueResponse]
