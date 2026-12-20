from datetime import date
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.modules.monthly_payments.domain.entities import Plan, PlanStatus
from app.modules.monthly_payments.domain.repositories import (
    CalendarEntry,
    MonthlyPaymentRepository,
)
from app.modules.monthly_payments.infrastructure.mappers import (
    copy_installment,
    installment_to_entity,
    plan_to_entity,
    plan_to_model,
)
from app.modules.monthly_payments.infrastructure.models import (
    MonthlyPaymentInstallmentModel,
    MonthlyPaymentPlanModel,
)


def _plans(user_id: UUID) -> Select[MonthlyPaymentPlanModel]:
    return (
        select(MonthlyPaymentPlanModel)
        .where(MonthlyPaymentPlanModel.user_id == user_id)
        .options(selectinload(MonthlyPaymentPlanModel.installments))
    )


class SqlAlchemyMonthlyPaymentRepository(MonthlyPaymentRepository):
    """Planes y renglones en PostgreSQL; nunca hace commit."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, plan: Plan) -> None:
        self._session.add(plan_to_model(plan))
        self._session.flush()

    def save(self, plan: Plan) -> None:
        model = self._session.get(MonthlyPaymentPlanModel, plan.id)
        if model is None:
            self.add(plan)
            return
        model.status = plan.status.value
        model.monthly_applied = plan.monthly_applied
        rows = {row.id: row for row in model.installments}
        for item in plan.installments:
            copy_installment(item, rows[item.id])
        self._session.flush()

    def get(self, user_id: UUID, plan_id: UUID) -> Plan | None:
        model = self._session.scalar(_plans(user_id).where(MonthlyPaymentPlanModel.id == plan_id))
        return plan_to_entity(model) if model else None

    def find_debt_id(
        self, user_id: UUID, *, plan_id: UUID | None = None, installment_id: UUID | None = None
    ) -> UUID | None:
        stmt = select(MonthlyPaymentPlanModel.debt_id).where(
            MonthlyPaymentPlanModel.user_id == user_id
        )
        if plan_id is not None:
            stmt = stmt.where(MonthlyPaymentPlanModel.id == plan_id)
        elif installment_id is not None:
            stmt = stmt.join(MonthlyPaymentInstallmentModel).where(
                MonthlyPaymentInstallmentModel.id == installment_id
            )
        else:
            return None
        return self._session.scalar(stmt)

    def get_by_installment(self, user_id: UUID, installment_id: UUID) -> Plan | None:
        plan_id = self._session.scalar(
            select(MonthlyPaymentInstallmentModel.plan_id).where(
                MonthlyPaymentInstallmentModel.id == installment_id,
                MonthlyPaymentInstallmentModel.user_id == user_id,
            )
        )
        return self.get(user_id, plan_id) if plan_id else None

    def list_plans(
        self, user_id: UUID, debt_id: UUID | None, status: PlanStatus | None
    ) -> list[Plan]:
        stmt = _plans(user_id).order_by(MonthlyPaymentPlanModel.created_at)
        if debt_id is not None:
            stmt = stmt.where(MonthlyPaymentPlanModel.debt_id == debt_id)
        if status is not None:
            stmt = stmt.where(MonthlyPaymentPlanModel.status == status.value)
        return [plan_to_entity(model) for model in self._session.scalars(stmt)]

    def calendar(
        self, user_id: UUID, start: date, end: date, debt_id: UUID | None
    ) -> list[CalendarEntry]:
        stmt = (
            select(MonthlyPaymentInstallmentModel, MonthlyPaymentPlanModel)
            .join(MonthlyPaymentPlanModel)
            .where(
                MonthlyPaymentInstallmentModel.user_id == user_id,
                MonthlyPaymentInstallmentModel.month.between(start, end),
                MonthlyPaymentPlanModel.status != PlanStatus.CANCELLED.value,
            )
            .order_by(MonthlyPaymentInstallmentModel.month, MonthlyPaymentPlanModel.created_at)
        )
        if debt_id is not None:
            stmt = stmt.where(MonthlyPaymentPlanModel.debt_id == debt_id)
        return [
            CalendarEntry(plan.debt_id, plan.id, plan.description, installment_to_entity(row))
            for row, plan in self._session.execute(stmt)
        ]
