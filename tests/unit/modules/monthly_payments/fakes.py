"""Dobles en memoria de los puertos de Pagos Mensuales."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.modules.monthly_payments.application.ports import DebtSnapshot
from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
)
from app.modules.monthly_payments.domain.repositories import (
    CalendarEntry,
    MonthlyPaymentRepository,
)

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
DEBT_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
ACCOUNT_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
TODAY = date(2026, 12, 19)


class InMemoryPlanRepository(MonthlyPaymentRepository):
    def __init__(self) -> None:
        self.plans: dict[UUID, Plan] = {}

    def add(self, plan: Plan) -> None:
        self.plans[plan.id] = plan

    def save(self, plan: Plan) -> None:
        self.plans[plan.id] = plan

    def get(self, user_id: UUID, plan_id: UUID) -> Plan | None:
        plan = self.plans.get(plan_id)
        return plan if plan and plan.user_id == user_id else None

    def find_debt_id(
        self, user_id: UUID, *, plan_id: UUID | None = None, installment_id: UUID | None = None
    ) -> UUID | None:
        plan = (
            self.plans.get(plan_id)
            if plan_id is not None
            else next(
                (
                    p
                    for p in self.plans.values()
                    if any(item.id == installment_id for item in p.installments)
                ),
                None,
            )
        )
        return plan.debt_id if plan and plan.user_id == user_id else None

    def get_by_installment(self, user_id: UUID, installment_id: UUID) -> Plan | None:
        return next(
            (
                plan
                for plan in self.plans.values()
                if plan.user_id == user_id
                and any(item.id == installment_id for item in plan.installments)
            ),
            None,
        )

    def list_plans(
        self, user_id: UUID, debt_id: UUID | None, status: PlanStatus | None
    ) -> list[Plan]:
        return [
            plan
            for plan in self.plans.values()
            if plan.user_id == user_id
            and (debt_id is None or plan.debt_id == debt_id)
            and (status is None or plan.status is status)
        ]

    def calendar(
        self, user_id: UUID, start: date, end: date, debt_id: UUID | None
    ) -> list[CalendarEntry]:
        return [
            CalendarEntry(plan.debt_id, plan.id, plan.description, item)
            for plan in self.list_plans(user_id, debt_id, None)
            if plan.status is not PlanStatus.CANCELLED
            for item in plan.installments
            if start <= item.month <= end
        ]


class FakeDebtGateway:
    def __init__(self, *snapshots: DebtSnapshot, owner: UUID = USER_ID) -> None:
        self.debts = {snapshot.id: snapshot for snapshot in snapshots}
        self.owner = owner

    def get_for_update(self, user_id: UUID, debt_id: UUID) -> DebtSnapshot:
        if user_id != self.owner or debt_id not in self.debts:
            raise MonthlyPaymentNotFoundError("La deuda no existe")
        return self.debts[debt_id]

    def set_total_debt(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None:
        debt = self.get_for_update(user_id, debt_id)
        if value > debt.total_debt and debt.credit_total is not None and value > debt.credit_total:
            raise MonthlyPaymentConflictError("Crédito disponible insuficiente")
        self.debts[debt_id] = replace(debt, total_debt=value)

    def set_monthly_payment(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None:
        debt = self.get_for_update(user_id, debt_id)
        self.debts[debt_id] = replace(debt, monthly_payment=value)

    def names(self, user_id: UUID) -> dict[UUID, str]:
        return {d.id: d.name for d in self.debts.values()} if user_id == self.owner else {}


class FakeAccountGateway:
    def __init__(self, balances: dict[UUID, Decimal] | None = None) -> None:
        self.balances = dict(balances or {})
        self.movements: list[tuple[str, UUID, Decimal, str]] = []

    def withdraw(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None:
        if self.balances.get(account_id, Decimal("0")) < amount:
            raise MonthlyPaymentConflictError("Saldo insuficiente")
        self.balances[account_id] -= amount
        self.movements.append(("withdraw", account_id, amount, label))

    def deposit(
        self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str
    ) -> None:
        self.balances[account_id] = self.balances.get(account_id, Decimal("0")) + amount
        self.movements.append(("deposit", account_id, amount, label))


class FixedClock:
    def __init__(self, today: date = TODAY) -> None:
        self._today = today

    def today(self) -> date:
        return self._today


def nu_card(**overrides: object) -> DebtSnapshot:
    values: dict[str, object] = {
        "id": DEBT_ID,
        "name": "NU",
        "total_debt": Decimal("10000"),
        "monthly_payment": Decimal("2000"),
        "credit_total": Decimal("50000"),
    }
    values.update(overrides)
    return DebtSnapshot(**values)  # type: ignore[arg-type]
