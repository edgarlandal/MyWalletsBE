import hashlib
import json
from collections.abc import Collection
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.modules.liabilities.application.dto import (
    CycleData,
    DebtData,
    NotificationData,
    PaymentData,
)
from app.modules.liabilities.application.ports import Clock, LiabilityRepository
from app.modules.liabilities.domain.debt import (
    DebtKind,
    DebtProfile,
    Rate,
    RateType,
    RateUnit,
    validate_monthly_payment,
)
from app.modules.liabilities.domain.errors import (
    LiabilityConflict,
    LiabilityNotFound,
    LiabilityValidationError,
)


class LiabilityUseCases:
    """Coordinates debt operations through a persistence port and injected clock."""

    def __init__(self, repository: LiabilityRepository, clock: Clock) -> None:
        self._repository = repository
        self._clock = clock

    def list_debts(
        self,
        user_id: UUID,
        kinds: Collection[str] | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[DebtData], int]:
        return self._repository.list_debts(user_id, kinds, status, limit, offset)

    def get_debt(self, user_id: UUID, debt_id: UUID) -> DebtData:
        debt = self._repository.get_debt(user_id, debt_id)
        if debt is None:
            raise LiabilityNotFound
        return debt

    def create_debt(
        self, user_id: UUID, values: dict[str, object], idempotency_key: str
    ) -> DebtData:
        self._validate_debt(values)
        if values.get("revolving") is None:
            values["revolving"] = values.get("kind") == DebtKind.CREDIT_CARD.value
        try:
            DebtProfile(
                str(values["name"]),
                DebtKind(str(values["kind"])),
                str(values.get("currency", "MXN")),
                Decimal(str(values.get("current_balance", "0"))),
                Decimal(str(values["credit_limit"]))
                if values.get("credit_limit") is not None
                else None,
                Decimal(str(values["original_amount"]))
                if values.get("original_amount") is not None
                else None,
                Decimal(str(values.get("credit_balance", "0"))),
                bool(values["revolving"]),
            )
            validate_monthly_payment(
                Decimal(str(values.get("current_balance", "0"))),
                Decimal(str(values.get("monthly_payment", "0"))),
            )
        except ValueError as exc:
            raise LiabilityValidationError(str(exc)) from exc
        timezone = str(values.get("timezone", "America/Mexico_City"))
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as exc:
            raise LiabilityValidationError("Zona horaria inválida") from exc
        signature = hashlib.sha256(
            json.dumps({key: str(value) for key, value in values.items()}, sort_keys=True).encode()
        ).hexdigest()
        return self._repository.create_debt(
            user_id, values, self._clock.today(timezone), idempotency_key, signature
        )

    def update_debt(self, user_id: UUID, debt_id: UUID, values: dict[str, object]) -> DebtData:
        debt = self._repository.get_debt(user_id, debt_id, lock=True)
        if debt is None:
            raise LiabilityNotFound
        expected_version = values.pop("expected_version", None)
        if expected_version is not None and expected_version != debt.version:
            raise LiabilityConflict(
                "La deuda cambió desde que se cargó; actualiza y vuelve a intentar"
            )
        if values:
            merged = asdict(debt)
            merged.update(values)
            self._validate_debt(merged)
            try:
                DebtProfile(
                    str(merged["name"]),
                    DebtKind(str(merged["kind"])),
                    str(merged["currency"]),
                    Decimal(str(merged["current_balance"])),
                    Decimal(str(merged["credit_limit"]))
                    if merged.get("credit_limit") is not None
                    else None,
                    Decimal(str(merged["original_amount"]))
                    if merged.get("original_amount") is not None
                    else None,
                    Decimal(str(merged["credit_balance"])),
                    bool(merged["revolving"]),
                )
                # Solo al tocar saldo o pago mensual: los abonos pueden dejar la deuda
                # por debajo del pago mensual y eso no debe bloquear otras ediciones.
                if values.keys() & {"current_balance", "monthly_payment"}:
                    validate_monthly_payment(
                        Decimal(str(merged["current_balance"])),
                        Decimal(str(merged["monthly_payment"])),
                    )
            except ValueError as exc:
                raise LiabilityValidationError(str(exc)) from exc
        updated = self._repository.update_debt(user_id, debt_id, values)
        if updated is None:
            raise LiabilityNotFound
        return updated

    def archive_debt(self, user_id: UUID, debt_id: UUID) -> None:
        if not self._repository.archive_debt(user_id, debt_id):
            raise LiabilityNotFound

    def current_cycle(self, user_id: UUID, debt_id: UUID) -> CycleData | None:
        debt = self.get_debt(user_id, debt_id)
        if debt.statement_day is None or debt.due_day is None:
            return None
        return self._repository.get_current_cycle(user_id, debt, self._clock.today(debt.timezone))

    def cycles(self, user_id: UUID, debt_id: UUID) -> list[CycleData]:
        debt = self.get_debt(user_id, debt_id)
        return self._repository.list_cycles(user_id, debt_id, self._clock.today(debt.timezone))

    def set_statement(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        balance: Decimal,
        minimum: Decimal,
        no_interest: Decimal,
    ) -> CycleData:
        if min(balance, minimum, no_interest) < 0 or minimum > no_interest or no_interest > balance:
            raise LiabilityValidationError(
                "Verifica saldo al corte, pago mínimo y pago para no generar intereses"
            )
        debt = self.get_debt(user_id, debt_id)
        cycle = self._repository.set_statement(
            user_id,
            debt_id,
            cycle_id,
            balance,
            minimum,
            no_interest,
            self._clock.today(debt.timezone),
        )
        if cycle is None:
            raise LiabilityNotFound
        return cycle

    def register_payment(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        values: dict[str, object],
        idempotency_key: str,
    ) -> PaymentData:
        debt = self._repository.get_debt(user_id, debt_id, lock=True)
        if debt is None:
            raise LiabilityNotFound
        cycle = next(
            (
                item
                for item in self._repository.list_cycles(
                    user_id, debt_id, self._clock.today(debt.timezone)
                )
                if item.id == cycle_id
            ),
            None,
        )
        if cycle is None:
            raise LiabilityNotFound
        amount = Decimal(str(values["amount"]))
        paid_on = values["paid_on"]
        if not isinstance(paid_on, date):
            raise LiabilityValidationError("La fecha de pago no es válida")
        if paid_on > self._clock.today(debt.timezone):
            raise LiabilityValidationError("La fecha de pago no puede ser futura")
        if amount <= 0:
            raise LiabilityValidationError("El monto del pago debe ser mayor que cero")
        return self._repository.register_payment(user_id, debt, cycle, values, idempotency_key)

    def payments(self, user_id: UUID, debt_id: UUID, cycle_id: UUID | None) -> list[PaymentData]:
        self.get_debt(user_id, debt_id)
        return self._repository.list_payments(user_id, debt_id, cycle_id)

    def void_payment(self, user_id: UUID, debt_id: UUID, payment_id: UUID, reason: str) -> None:
        if not self._repository.void_payment(user_id, debt_id, payment_id, reason):
            raise LiabilityNotFound

    def update_payment(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID, values: dict[str, object]
    ) -> PaymentData:
        if not values:
            raise LiabilityValidationError("Indica al menos un campo para actualizar")
        if "amount" in values and Decimal(str(values["amount"])) <= 0:
            raise LiabilityValidationError("El monto debe ser mayor que cero")
        if "paid_on" in values:
            debt = self.get_debt(user_id, debt_id)
            paid_on = values["paid_on"]
            if isinstance(paid_on, date) and paid_on > self._clock.today(debt.timezone):
                raise LiabilityValidationError("La fecha de pago no puede ser futura")
        payment = self._repository.update_payment(user_id, debt_id, payment_id, values)
        if payment is None:
            raise LiabilityNotFound
        return payment

    def current_cycle_id(self, user_id: UUID, debt_id: UUID) -> UUID:
        cycle = self.current_cycle(user_id, debt_id)
        if cycle is None:
            raise LiabilityValidationError("Esta deuda no tiene calendario de corte y pago")
        return cycle.id

    def reminder_settings(self, user_id: UUID, debt_id: UUID) -> dict[str, object]:
        self.get_debt(user_id, debt_id)
        return self._repository.reminder_settings(user_id, debt_id) or {
            "debt_id": debt_id,
            "statement_offsets": [7, 3, 1, 0],
            "due_offsets": [7, 3, 1, 0],
            "high_utilization_threshold": None,
            "enabled": True,
        }

    def save_reminder_settings(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> dict[str, object]:
        self.get_debt(user_id, debt_id)
        return self._repository.save_reminder_settings(user_id, debt_id, values)

    def generate_notifications(self, user_id: UUID) -> int:
        debts, _ = self._repository.list_debts(user_id, None, "active", 100, 0)
        unique_debts = {debt.id: debt for debt in debts}
        return sum(
            self._repository.generate_debt_notifications(
                user_id,
                debt,
                self._clock.today(debt.timezone),
            )
            for debt in unique_debts.values()
        )

    def notifications(self, user_id: UUID) -> list[NotificationData]:
        return self._repository.list_notifications(user_id)

    def mark_notification_read(self, user_id: UUID, notification_id: UUID) -> None:
        if not self._repository.mark_notification_read(user_id, notification_id):
            raise LiabilityNotFound

    def snooze_notification(self, user_id: UUID, notification_id: UUID, until: date) -> None:
        if until <= self._clock.today("America/Mexico_City"):
            raise LiabilityValidationError("La fecha para posponer debe ser futura")
        if not self._repository.snooze_notification(user_id, notification_id, until):
            raise LiabilityNotFound

    def installment_plans(self, user_id: UUID, debt_id: UUID) -> list[dict[str, object]]:
        self.get_debt(user_id, debt_id)
        return self._repository.list_installment_plans(user_id, debt_id)

    def create_installment_plan(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> dict[str, object]:
        debt = self.get_debt(user_id, debt_id)
        if debt.kind != DebtKind.CREDIT_CARD.value:
            raise LiabilityValidationError("Los planes MSI solo aplican a tarjetas")
        term_months = values.get("term_months")
        installment_amount = values.get("installment_amount")
        original_amount = values.get("original_amount")
        if (
            not isinstance(term_months, int)
            or installment_amount is None
            or original_amount is None
        ):
            raise LiabilityValidationError("Faltan datos del plan MSI")
        if term_months * Decimal(str(installment_amount)) < Decimal(str(original_amount)):
            raise LiabilityValidationError("El plazo y la mensualidad no cubren el monto original")
        return self._repository.create_installment_plan(user_id, debt_id, values)

    def apply_credit_balance(
        self, user_id: UUID, debt_id: UUID, cycle_id: UUID, amount: Decimal, idempotency_key: str
    ) -> CycleData:
        if amount <= 0:
            raise LiabilityValidationError("El monto debe ser mayor que cero")
        debt = self.get_debt(user_id, debt_id)
        cycle = self._repository.apply_credit_balance(
            user_id,
            debt_id,
            cycle_id,
            amount,
            idempotency_key,
            self._clock.today(debt.timezone),
        )
        if cycle is None:
            raise LiabilityConflict("No se pudo aplicar el saldo a favor solicitado")
        return cycle

    @staticmethod
    def _validate_debt(values: dict[str, object], partial: bool = False) -> None:
        if "kind" in values and values["kind"] not in {kind.value for kind in DebtKind}:
            raise LiabilityValidationError("Tipo de deuda inválido")
        if "last_four_digits" in values:
            last_four = values["last_four_digits"]
            if last_four is not None and (
                not isinstance(last_four, str) or len(last_four) != 4 or not last_four.isdigit()
            ):
                raise LiabilityValidationError(
                    "Los últimos dígitos deben ser exactamente cuatro números"
                )
        for key in ("statement_day", "due_day"):
            day = values.get(key)
            if day is not None and (
                not isinstance(day, int) or isinstance(day, bool) or not 1 <= day <= 31
            ):
                raise LiabilityValidationError("Los días de corte y pago deben estar entre 1 y 31")
        for prefix in ("ordinary_rate", "late_rate"):
            rate = values.get(prefix)
            unit = values.get(f"{prefix}_unit")
            rate_type = values.get(f"{prefix}_type")
            if rate is not None:
                try:
                    valid_from = values.get(f"{prefix}_valid_from")
                    if not isinstance(valid_from, date):
                        valid_from = date.min
                    Rate(
                        Decimal(str(rate)),
                        RateUnit(str(unit)),
                        RateType(str(rate_type)),
                        valid_from,
                    )
                except (ValueError, TypeError) as exc:
                    raise LiabilityValidationError(
                        f"La tasa {prefix} requiere valor, unidad y tipo válidos"
                    ) from exc
            elif any(
                values.get(f"{prefix}_{suffix}") is not None
                for suffix in ("unit", "type", "valid_from")
            ):
                raise LiabilityValidationError(
                    f"La tasa {prefix} requiere valor, unidad, tipo y vigencia"
                )
        if values.get("statement_day") is None and values.get("due_day") is not None:
            raise LiabilityValidationError(
                "El día de corte y el día de pago deben capturarse juntos"
            )
        if values.get("due_day") is None and values.get("statement_day") is not None:
            raise LiabilityValidationError(
                "El día de corte y el día de pago deben capturarse juntos"
            )
        if not partial and not values.get("name"):
            raise LiabilityValidationError("El nombre es obligatorio")
        if "kind" in values and values["kind"] == DebtKind.CREDIT_CARD.value:
            limit = values.get("credit_limit")
            if limit is None or Decimal(str(limit)) <= 0:
                raise LiabilityValidationError("El límite de la tarjeta debe ser mayor que cero")
