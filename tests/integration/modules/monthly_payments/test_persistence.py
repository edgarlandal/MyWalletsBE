"""Repositorio y adaptadores de Pagos Mensuales sobre SQLite en memoria."""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.modules.auth.infrastructure import models as auth_models  # noqa: F401
from app.modules.finance.infrastructure.models import AccountModel, TransactionModel
from app.modules.liabilities import public_api as liabilities
from app.modules.liabilities.infrastructure.models import DebtRecord
from app.modules.monthly_payments.domain.entities import InstallmentStatus, Plan, PlanStatus
from app.modules.monthly_payments.domain.exceptions import (
    MonthlyPaymentConflictError,
    MonthlyPaymentNotFoundError,
)
from app.modules.monthly_payments.domain.schedule import PlanKind
from app.modules.monthly_payments.infrastructure.gateways import (
    SqlAlchemyAccountGateway,
    SqlAlchemyDebtGateway,
)
from app.modules.monthly_payments.infrastructure.repositories import (
    SqlAlchemyMonthlyPaymentRepository,
)
from app.shared.infrastructure.base_model import Base

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")
JANUARY = date(2027, 1, 1)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def add_debt(db: Session, **overrides: object) -> DebtRecord:
    values: dict[str, object] = {
        "user_id": USER_ID,
        "name": "NU",
        "kind": "credit_card",
        "credit_limit": Decimal("50000.00"),
        "current_balance": Decimal("10000.00"),
        "monthly_payment": Decimal("2000.00"),
    }
    values.update(overrides)
    record = DebtRecord(**values)
    db.add(record)
    db.commit()
    return record


def new_plan(debt_id: UUID, user_id: UUID = USER_ID, amounts: tuple[str, ...] = ("500",) * 3):
    return Plan.build(
        user_id=user_id,
        debt_id=debt_id,
        kind=PlanKind.PURCHASE,
        description="Televisión",
        principal=Decimal("1500"),
        charge=Decimal("0"),
        amounts=[Decimal(a) for a in amounts],
        first_month=JANUARY,
        purchase_date=date(2026, 12, 10),
    )


def test_repository_roundtrip_keeps_installments_in_order(db):
    debt = add_debt(db)
    repo = SqlAlchemyMonthlyPaymentRepository(db)
    plan = new_plan(debt.id, amounts=("500", "400", "300"))
    repo.add(plan)
    db.commit()
    db.expunge_all()

    loaded = repo.get(USER_ID, plan.id)

    assert loaded is not None
    assert [(i.number, i.amount) for i in loaded.installments] == [
        (1, Decimal("500.00")),
        (2, Decimal("400.00")),
        (3, Decimal("300.00")),
    ]
    assert (loaded.kind, loaded.status, loaded.monthly_share) == (
        PlanKind.PURCHASE,
        PlanStatus.ACTIVE,
        Decimal("500.00"),
    )


def test_repository_save_persists_payment_state(db):
    debt = add_debt(db)
    repo = SqlAlchemyMonthlyPaymentRepository(db)
    plan = new_plan(debt.id)
    repo.add(plan)
    db.commit()
    plan.installments[0].pay(Decimal("600"), date(2026, 12, 19), None)
    repo.save(plan)
    db.commit()
    db.expunge_all()

    loaded = repo.get(USER_ID, plan.id)

    first = loaded.installments[0]
    assert (first.status, first.paid_amount, first.overpaid_amount) == (
        InstallmentStatus.PAID,
        Decimal("600.00"),
        Decimal("100.00"),
    )


def test_repository_get_by_installment_scoped_to_user(db):
    debt = add_debt(db)
    repo = SqlAlchemyMonthlyPaymentRepository(db)
    plan = new_plan(debt.id)
    repo.add(plan)
    db.commit()

    assert repo.get_by_installment(USER_ID, plan.installments[1].id).id == plan.id
    assert repo.get_by_installment(OTHER_USER_ID, plan.installments[1].id) is None
    assert repo.get(OTHER_USER_ID, plan.id) is None


def test_repository_calendar_filters_range_debt_and_cancelled(db):
    nu, bbva = add_debt(db), add_debt(db, name="BBVA")
    repo = SqlAlchemyMonthlyPaymentRepository(db)
    kept, other, cancelled = new_plan(nu.id), new_plan(bbva.id), new_plan(nu.id)
    cancelled.cancel()
    for plan in (kept, other, cancelled):
        repo.add(plan)
    db.commit()

    entries = repo.calendar(USER_ID, JANUARY, date(2027, 2, 1), nu.id)

    assert {(e.plan_id, e.installment.number) for e in entries} == {(kept.id, 1), (kept.id, 2)}


def test_repository_list_plans_filters_status(db):
    debt = add_debt(db)
    repo = SqlAlchemyMonthlyPaymentRepository(db)
    active, cancelled = new_plan(debt.id), new_plan(debt.id)
    cancelled.cancel()
    repo.add(active)
    repo.add(cancelled)
    db.commit()

    assert [p.id for p in repo.list_plans(USER_ID, debt.id, PlanStatus.ACTIVE)] == [active.id]
    assert len(repo.list_plans(USER_ID, None, None)) == 2


def test_debt_gateway_reads_and_updates_through_public_api(db):
    debt = add_debt(db)
    gateway = SqlAlchemyDebtGateway(db)

    gateway.set_total_debt(USER_ID, debt.id, Decimal("11200"))
    gateway.set_monthly_payment(USER_ID, debt.id, Decimal("2400"))
    snapshot = gateway.get_for_update(USER_ID, debt.id)

    assert (snapshot.name, snapshot.total_debt, snapshot.monthly_payment) == (
        "NU",
        Decimal("11200.00"),
        Decimal("2400.00"),
    )


def test_debt_gateway_translates_credit_limit_to_conflict(db):
    debt = add_debt(db)

    with pytest.raises(MonthlyPaymentConflictError):
        SqlAlchemyDebtGateway(db).set_total_debt(USER_ID, debt.id, Decimal("60000"))


def test_debt_gateway_unknown_debt_raises_not_found(db):
    add_debt(db)

    with pytest.raises(MonthlyPaymentNotFoundError):
        SqlAlchemyDebtGateway(db).get_for_update(OTHER_USER_ID, UUID(int=1))


def test_account_gateway_withdraw_creates_debt_payment_transaction(db):
    account = AccountModel(user_id=USER_ID, name="Cheques", balance=Decimal("5000"))
    db.add(account)
    db.commit()

    SqlAlchemyAccountGateway(db).withdraw(
        USER_ID, account.id, Decimal("400"), date(2026, 12, 19), "Mensualidad: TV"
    )
    db.commit()  # el Unit of Work real hace este commit

    db.refresh(account)
    movement = db.scalar(select(TransactionModel))
    assert account.balance == Decimal("4600.00")
    assert movement.description == "Pago de deuda: Mensualidad: TV"


def test_list_debt_names_excludes_archived_and_other_users(db):
    nu = add_debt(db)
    add_debt(db, name="Vieja", status="archived")
    add_debt(db, name="Ajena", user_id=OTHER_USER_ID)

    assert liabilities.list_debt_names(db, USER_ID) == {nu.id: "NU"}
