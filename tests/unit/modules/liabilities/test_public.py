"""Interfaz pública de Deudas sobre una base SQLite en memoria."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.modules.identity.infrastructure import models as identity_models  # noqa: F401
from app.modules.liabilities import public_api as public
from app.modules.liabilities.infrastructure.models import DebtAuditRecord, DebtRecord
from app.shared.infrastructure.base_model import Base

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db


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


def test_get_for_update_maps_account_vocabulary(session):
    debt = add_debt(session)

    snapshot = public.get_for_update(session, USER_ID, debt.id)

    assert snapshot == public.AccountSnapshot(
        id=debt.id,
        name="NU",
        currency="MXN",
        credit_total=Decimal("50000.00"),
        total_debt=Decimal("10000.00"),
        monthly_payment=Decimal("2000.00"),
        version=1,
    )


@pytest.mark.parametrize(
    "debt_id_for", ["other_user", "archived", "missing"], ids=["ajena", "archivada", "inexistente"]
)
def test_get_for_update_hides_foreign_archived_and_missing_accounts(session, debt_id_for):
    if debt_id_for == "other_user":
        debt_id = add_debt(session, user_id=OTHER_USER_ID).id
    elif debt_id_for == "archived":
        debt_id = add_debt(session, status="archived").id
    else:
        debt_id = uuid4()

    with pytest.raises(public.AccountNotFoundError):
        public.get_for_update(session, USER_ID, debt_id)


def test_set_total_debt_accepts_exactly_the_credit_total(session):
    debt = add_debt(session)

    snapshot = public.set_total_debt(session, USER_ID, debt.id, Decimal("50000.00"))

    assert snapshot.total_debt == Decimal("50000.00")
    assert snapshot.version == 2


def test_set_total_debt_rejects_one_cent_over_credit_total(session):
    debt = add_debt(session)

    with pytest.raises(public.CreditLimitExceededError) as error:
        public.set_total_debt(session, USER_ID, debt.id, Decimal("50000.01"))

    assert error.value.available_credit == Decimal("40000.00")


def test_set_total_debt_allows_decrease_on_overdrawn_card(session):
    debt = add_debt(session, current_balance=Decimal("60000.00"))

    snapshot = public.set_total_debt(session, USER_ID, debt.id, Decimal("55000.00"))

    assert snapshot.total_debt == Decimal("55000.00")


def test_set_total_debt_skips_v1_for_loans_without_credit_total(session):
    debt = add_debt(session, kind="personal_loan", credit_limit=None)

    snapshot = public.set_total_debt(session, USER_ID, debt.id, Decimal("999999.00"))

    assert snapshot.credit_total is None
    assert snapshot.total_debt == Decimal("999999.00")


def test_set_total_debt_rejects_negative_values(session):
    debt = add_debt(session)

    with pytest.raises(ValueError):
        public.set_total_debt(session, USER_ID, debt.id, Decimal("-0.01"))


def test_set_total_debt_to_zero_settles_and_reactivates(session):
    debt = add_debt(session, monthly_payment=Decimal("0"))

    public.set_total_debt(session, USER_ID, debt.id, Decimal("0"))
    assert debt.status == "settled"
    public.set_total_debt(session, USER_ID, debt.id, Decimal("100.00"))
    assert debt.status == "active"


def test_set_monthly_payment_validates_against_adjusted_total_debt(session):
    debt = add_debt(session)
    public.set_total_debt(session, USER_ID, debt.id, Decimal("24466.53"))

    snapshot = public.set_monthly_payment(session, USER_ID, debt.id, Decimal("3205.55"))

    assert snapshot.monthly_payment == Decimal("3205.55")
    assert snapshot.version == 3


@pytest.mark.parametrize("amount", ["10000.01", "-0.01"])
def test_set_monthly_payment_rejects_values_outside_total_debt(session, amount):
    debt = add_debt(session)

    with pytest.raises(public.MonthlyPaymentExceedsDebtError):
        public.set_monthly_payment(session, USER_ID, debt.id, Decimal(amount))


def test_adjustments_are_audited_and_left_uncommitted(session):
    debt = add_debt(session)

    public.set_total_debt(session, USER_ID, debt.id, Decimal("12000.00"))
    session.rollback()

    session.refresh(debt)
    assert debt.current_balance == Decimal("10000.00")
    assert session.scalars(select(DebtAuditRecord)).all() == []


def test_adjustment_writes_audit_entry(session):
    debt = add_debt(session)

    public.set_monthly_payment(session, USER_ID, debt.id, Decimal("1500.00"))

    audit = session.scalars(select(DebtAuditRecord)).one()
    assert audit.action == "external_adjustment"
    assert audit.details == {"monthly_payment": "2000.00 -> 1500.00"}
