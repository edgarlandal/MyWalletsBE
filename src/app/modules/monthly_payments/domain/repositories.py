from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.modules.monthly_payments.domain.entities import Installment, Plan, PlanStatus


@dataclass(frozen=True, slots=True)
class CalendarEntry:
    debt_id: UUID
    plan_id: UUID
    description: str
    installment: Installment


class MonthlyPaymentRepository(ABC):
    """Persistencia de planes con sus renglones; nunca hace commit."""

    @abstractmethod
    def add(self, plan: Plan) -> None: ...

    @abstractmethod
    def save(self, plan: Plan) -> None: ...

    @abstractmethod
    def get(self, user_id: UUID, plan_id: UUID) -> Plan | None: ...

    @abstractmethod
    def find_debt_id(
        self, user_id: UUID, *, plan_id: UUID | None = None, installment_id: UUID | None = None
    ) -> UUID | None:
        """Deuda a la que pertenece el plan o renglón, sin cargarlo (para bloquearla antes)."""

    @abstractmethod
    def get_by_installment(self, user_id: UUID, installment_id: UUID) -> Plan | None: ...

    @abstractmethod
    def list_plans(
        self, user_id: UUID, debt_id: UUID | None, status: PlanStatus | None
    ) -> list[Plan]: ...

    @abstractmethod
    def calendar(
        self, user_id: UUID, start: date, end: date, debt_id: UUID | None
    ) -> list[CalendarEntry]: ...
