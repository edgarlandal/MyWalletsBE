"""Reglas de aplicación compartidas por varios casos de uso de deudas."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.modules.liabilities.application.dtos import DebtDetailOutput
from app.modules.liabilities.application.ports import Clock
from app.modules.liabilities.domain.calendar import next_statement_date
from app.modules.liabilities.domain.debt import (
    DebtKind,
    DebtProfile,
    Rate,
    RateType,
    RateUnit,
    validate_monthly_payment,
)
from app.modules.liabilities.domain.entities import CycleData, DebtData
from app.modules.liabilities.domain.exceptions import (
    LiabilityNotFoundError,
    LiabilityValidationError,
)
from app.modules.liabilities.domain.repositories import LiabilityRepository

DEFAULT_TIMEZONE = "America/Mexico_City"
LAST_FOUR_LENGTH = 4
FIRST_DAY, LAST_DAY = 1, 31
RATE_PREFIXES = ("ordinary_rate", "late_rate")


def require_debt(
    repository: LiabilityRepository, user_id: UUID, debt_id: UUID, lock: bool = False
) -> DebtData:
    debt = repository.get_debt(user_id, debt_id, lock=lock)
    if debt is None:
        raise LiabilityNotFoundError
    return debt


def ensure_valid_timezone(timezone: str) -> None:
    try:
        ZoneInfo(timezone)
    # ValueError: rutas como ../x; OSError: carpetas como America.
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise LiabilityValidationError("Zona horaria inválida") from exc


def idempotency_signature(values: Mapping[str, object]) -> str:
    payload = json.dumps({key: str(value) for key, value in values.items()}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def _optional_decimal(value: object) -> Decimal | None:
    return Decimal(str(value)) if value is not None else None


def check_profile(values: Mapping[str, object], check_monthly_payment: bool) -> None:
    """Valida invariantes de dominio (DebtProfile y V2) sobre los valores completos."""
    try:
        DebtProfile(
            str(values["name"]),
            DebtKind(str(values["kind"])),
            str(values.get("currency", "MXN")),
            Decimal(str(values.get("current_balance", "0"))),
            _optional_decimal(values.get("credit_limit")),
            _optional_decimal(values.get("original_amount")),
            Decimal(str(values.get("credit_balance", "0"))),
            bool(values["revolving"]),
        )
        if check_monthly_payment:
            validate_monthly_payment(
                Decimal(str(values.get("current_balance", "0"))),
                Decimal(str(values.get("monthly_payment", "0"))),
            )
    except ValueError as exc:
        raise LiabilityValidationError(str(exc)) from exc


def validate_debt_values(values: Mapping[str, object]) -> None:
    """Valida formato de los campos capturados antes de construir el perfil de dominio."""
    _check_kind(values)
    _check_last_four(values)
    _check_days(values)
    for prefix in RATE_PREFIXES:
        _check_rate(values, prefix)
    if (values.get("statement_day") is None) != (values.get("due_day") is None):
        raise LiabilityValidationError("El día de corte y el día de pago deben capturarse juntos")
    if not values.get("name"):
        raise LiabilityValidationError("El nombre es obligatorio")
    if values.get("kind") == DebtKind.CREDIT_CARD.value:
        limit = values.get("credit_limit")
        if limit is None or Decimal(str(limit)) <= 0:
            raise LiabilityValidationError("El límite de la tarjeta debe ser mayor que cero")


def _check_kind(values: Mapping[str, object]) -> None:
    if "kind" in values and values["kind"] not in {kind.value for kind in DebtKind}:
        raise LiabilityValidationError("Tipo de deuda inválido")


def _check_last_four(values: Mapping[str, object]) -> None:
    last_four = values.get("last_four_digits")
    if last_four is None:
        return
    if not isinstance(last_four, str) or len(last_four) != LAST_FOUR_LENGTH:
        raise LiabilityValidationError("Los últimos dígitos deben ser exactamente cuatro números")
    if not last_four.isdigit():
        raise LiabilityValidationError("Los últimos dígitos deben ser exactamente cuatro números")


def _check_days(values: Mapping[str, object]) -> None:
    for key in ("statement_day", "due_day"):
        day = values.get(key)
        if day is None:
            continue
        if not isinstance(day, int) or isinstance(day, bool) or not FIRST_DAY <= day <= LAST_DAY:
            raise LiabilityValidationError("Los días de corte y pago deben estar entre 1 y 31")


def _check_rate(values: Mapping[str, object], prefix: str) -> None:
    rate = values.get(prefix)
    if rate is None:
        if any(
            values.get(f"{prefix}_{suffix}") is not None
            for suffix in ("unit", "type", "valid_from")
        ):
            raise LiabilityValidationError(
                f"La tasa {prefix} requiere valor, unidad, tipo y vigencia"
            )
        return
    valid_from = values.get(f"{prefix}_valid_from")
    try:
        Rate(
            Decimal(str(rate)),
            RateUnit(str(values.get(f"{prefix}_unit"))),
            RateType(str(values.get(f"{prefix}_type"))),
            valid_from if isinstance(valid_from, date) else date.min,
        )
    except (ValueError, TypeError) as exc:
        raise LiabilityValidationError(
            f"La tasa {prefix} requiere valor, unidad y tipo válidos"
        ) from exc


def current_cycle(
    repository: LiabilityRepository, clock: Clock, user_id: UUID, debt: DebtData
) -> CycleData | None:
    """Ciclo vigente; lo crea si falta (escribe, así que el llamador debe hacer commit)."""
    if debt.statement_day is None or debt.due_day is None:
        return None
    return repository.get_current_cycle(user_id, debt, clock.today(debt.timezone))


def build_detail(
    repository: LiabilityRepository, clock: Clock, user_id: UUID, debt: DebtData
) -> DebtDetailOutput:
    return build_details(repository, clock, user_id, [debt])[0]


def build_details(
    repository: LiabilityRepository, clock: Clock, user_id: UUID, debts: Sequence[DebtData]
) -> list[DebtDetailOutput]:
    """Detalle de varias deudas; los atrasos se leen en una sola consulta."""
    owed = {
        debt.id: clock.today(debt.timezone)
        for debt in debts
        if debt.status == "active" and debt.current_balance > 0
    }
    overdue: defaultdict[UUID, list[CycleData]] = defaultdict(list)
    for item in repository.list_overdue_cycles(user_id, owed):
        overdue[item.debt_id].append(item)
    details = []
    for debt in debts:
        cycle = current_cycle(repository, clock, user_id, debt)
        today = clock.today(debt.timezone)
        details.append(
            DebtDetailOutput(
                debt=debt,
                cycle=cycle,
                today=today,
                next_statement_date=(
                    next_statement_date(today, debt.statement_day) if debt.statement_day else None
                ),
                next_due_date=cycle.due_date if cycle else debt.next_due_date,
                overdue_cycles=[c for c in overdue[debt.id] if cycle and c.id != cycle.id],
            )
        )
    return details


CARD_KINDS = frozenset({DebtKind.CREDIT_CARD.value})
LOAN_KINDS = frozenset(kind.value for kind in DebtKind) - CARD_KINDS
