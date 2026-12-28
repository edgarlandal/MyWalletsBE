from collections.abc import Collection, Mapping
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.modules.liabilities.domain.entities import (
    CycleData,
    DebtData,
    NotificationData,
    PaymentData,
)


class LiabilityRepository(Protocol):
    """Persistencia de deudas. No hace commit: lo controla el Unit of Work."""

    def list_user_ids_with_debts(self) -> list[UUID]: ...
    def list_debts(
        self,
        user_id: UUID,
        kinds: Collection[str] | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[DebtData], int]: ...
    def get_debt(self, user_id: UUID, debt_id: UUID, lock: bool = False) -> DebtData | None: ...
    def create_debt(
        self,
        user_id: UUID,
        values: dict[str, object],
        today: date,
        idempotency_key: str,
        idempotency_signature: str,
    ) -> DebtData: ...
    def update_debt(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> DebtData | None: ...
    def archive_debt(self, user_id: UUID, debt_id: UUID) -> bool: ...
    def get_current_cycle(self, user_id: UUID, debt: DebtData, today: date) -> CycleData | None: ...
    def list_overdue_cycles(
        self, user_id: UUID, today_by_debt: Mapping[UUID, date]
    ) -> list[CycleData]:
        """Ciclos vencidos con el mínimo sin cubrir, del más antiguo al más reciente."""
        ...

    def list_cycles(self, user_id: UUID, debt_id: UUID, today: date) -> list[CycleData]: ...
    def set_statement(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        balance: Decimal,
        minimum: Decimal,
        no_interest: Decimal,
        today: date,
    ) -> CycleData | None: ...
    def register_payment(
        self,
        user_id: UUID,
        debt: DebtData,
        cycle: CycleData,
        values: dict[str, object],
        idempotency_key: str,
    ) -> PaymentData: ...
    def list_payments(
        self, user_id: UUID, debt_id: UUID, cycle_id: UUID | None
    ) -> list[PaymentData]: ...
    def void_payment(self, user_id: UUID, debt_id: UUID, payment_id: UUID, reason: str) -> bool: ...
    def apply_credit_balance(
        self,
        user_id: UUID,
        debt_id: UUID,
        cycle_id: UUID,
        amount: Decimal,
        idempotency_key: str,
        today: date,
    ) -> CycleData | None: ...
    def update_payment(
        self, user_id: UUID, debt_id: UUID, payment_id: UUID, values: dict[str, object]
    ) -> PaymentData | None: ...
    def list_notifications(self, user_id: UUID, today: date) -> list[NotificationData]: ...
    def mark_notification_read(self, user_id: UUID, notification_id: UUID) -> bool: ...
    def snooze_notification(self, user_id: UUID, notification_id: UUID, until: date) -> bool: ...
    def reminder_settings(self, user_id: UUID, debt_id: UUID) -> dict[str, object] | None: ...
    def save_reminder_settings(
        self, user_id: UUID, debt_id: UUID, values: dict[str, object]
    ) -> dict[str, object]: ...
    def generate_debt_notifications(self, user_id: UUID, debt: DebtData, today: date) -> int: ...
