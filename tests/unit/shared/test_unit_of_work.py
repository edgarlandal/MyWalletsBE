import pytest
from tests.fakes import FakeUnitOfWork


def test_unit_of_work_error_inside_block_rolls_back() -> None:
    uow = FakeUnitOfWork()

    with pytest.raises(RuntimeError), uow:
        raise RuntimeError

    assert uow.rollbacks == 1


def test_unit_of_work_success_does_not_roll_back() -> None:
    uow = FakeUnitOfWork()

    with uow:
        uow.commit()

    assert (uow.commits, uow.rollbacks) == (1, 0)
