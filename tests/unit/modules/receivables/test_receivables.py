"""Reglas de Me deben: alta, abonos, total pendiente y borrado."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.modules.receivables.application.dtos import CreateReceivableInput
from app.modules.receivables.application.use_cases.create_receivable import (
    CreateReceivableUseCase,
)
from app.modules.receivables.application.use_cases.delete_receivable import (
    DeleteReceivableUseCase,
)
from app.modules.receivables.application.use_cases.list_receivables import (
    ListReceivablesUseCase,
)
from app.modules.receivables.application.use_cases.register_payment import (
    RegisterPaymentUseCase,
)
from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.domain.exceptions import (
    ReceivableNotFoundError,
    ReceivableValidationError,
)
from app.modules.receivables.domain.repositories import ReceivableRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork

USER_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee")


class InMemoryReceivableRepository(ReceivableRepository):
    def __init__(self) -> None:
        self.items: dict[UUID, Receivable] = {}

    def add(self, receivable: Receivable) -> None:
        self.items[receivable.id] = receivable

    def save(self, receivable: Receivable) -> None:
        self.items[receivable.id] = receivable

    def get(self, user_id: UUID, receivable_id: UUID) -> Receivable | None:
        item = self.items.get(receivable_id)
        return item if item and item.user_id == user_id else None

    def list_for_user(self, user_id: UUID) -> list[Receivable]:
        return [item for item in self.items.values() if item.user_id == user_id]

    def delete(self, receivable: Receivable) -> None:
        del self.items[receivable.id]


class FakeUnitOfWork(AbstractUnitOfWork):
    def __init__(self) -> None:
        self.commits = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass


@pytest.fixture
def repo() -> InMemoryReceivableRepository:
    return InMemoryReceivableRepository()


def create(repo: InMemoryReceivableRepository, amount: str = "1000") -> Receivable:
    data = CreateReceivableInput(USER_ID, "Juan", "Préstamo", Decimal(amount))
    return CreateReceivableUseCase(repo, FakeUnitOfWork()).execute(data)


def test_create_receivable_starts_unpaid(repo):
    item = create(repo)

    assert item.paid_amount == Decimal("0")
    assert item.remaining == Decimal("1000")
    assert item.settled is False
    assert repo.items[item.id] is item


def test_register_payment_partial_lowers_remaining(repo):
    item = create(repo)
    uow = FakeUnitOfWork()

    result = RegisterPaymentUseCase(repo, uow).execute(USER_ID, item.id, Decimal("400"))

    assert result.paid_amount == Decimal("400")
    assert result.remaining == Decimal("600")
    assert result.settled is False
    assert uow.commits == 1


def test_register_payment_full_settles(repo):
    item = create(repo)

    result = RegisterPaymentUseCase(repo, FakeUnitOfWork()).execute(
        USER_ID, item.id, Decimal("1000")
    )

    assert result.remaining == Decimal("0")
    assert result.settled is True


def test_register_payment_over_remaining_raises(repo):
    item = create(repo)

    with pytest.raises(ReceivableValidationError):
        RegisterPaymentUseCase(repo, FakeUnitOfWork()).execute(USER_ID, item.id, Decimal("1001"))
    assert repo.items[item.id].paid_amount == Decimal("0")


def test_register_payment_other_user_not_found(repo):
    item = create(repo)

    with pytest.raises(ReceivableNotFoundError):
        RegisterPaymentUseCase(repo, FakeUnitOfWork()).execute(
            OTHER_USER_ID, item.id, Decimal("10")
        )


def test_list_receivables_sums_only_remaining(repo):
    first = create(repo, "1000")
    create(repo, "500")
    RegisterPaymentUseCase(repo, FakeUnitOfWork()).execute(USER_ID, first.id, Decimal("300"))

    result = ListReceivablesUseCase(repo).execute(USER_ID)

    assert len(result.items) == 2
    assert result.total_pending == Decimal("1200")


def test_list_receivables_empty_total_zero(repo):
    assert ListReceivablesUseCase(repo).execute(USER_ID).total_pending == Decimal("0")


def test_delete_receivable_removes_it(repo):
    item = create(repo)

    DeleteReceivableUseCase(repo, FakeUnitOfWork()).execute(USER_ID, item.id)

    assert item.id not in repo.items


def test_delete_receivable_missing_raises(repo):
    with pytest.raises(ReceivableNotFoundError):
        DeleteReceivableUseCase(repo, FakeUnitOfWork()).execute(USER_ID, uuid4())
