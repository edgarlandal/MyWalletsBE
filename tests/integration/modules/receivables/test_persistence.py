"""Repositorio de Me deben sobre SQLite en memoria."""

from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.modules.auth.infrastructure import models as auth_models  # noqa: F401
from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.infrastructure.repositories import SqlAlchemyReceivableRepository
from app.shared.infrastructure.base_model import Base

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_repository_round_trip_save_and_delete(db):
    repo = SqlAlchemyReceivableRepository(db)
    item = Receivable(USER_ID, "Juan", None, Decimal("1000.00"))
    repo.add(item)
    item.register_payment(Decimal("250.00"))
    repo.save(item)
    db.commit()

    loaded = repo.get(USER_ID, item.id)
    hidden = repo.get(OTHER_USER_ID, item.id)
    listed = repo.list_for_user(USER_ID)
    repo.delete(item)
    db.commit()

    assert loaded is not None
    assert loaded.paid_amount == Decimal("250.00")
    assert loaded.reason is None
    assert hidden is None
    assert [r.id for r in listed] == [item.id]
    assert repo.list_for_user(USER_ID) == []
