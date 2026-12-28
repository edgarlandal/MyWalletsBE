from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from app.shared.application.unit_of_work import AbstractUnitOfWork

_DEFERRED = "deferred_commit"


@contextmanager
def deferred_commit(session: Session) -> Iterator[None]:
    """Dentro del bloque los Unit of Work no confirman: lo hace quien abrió el bloque."""
    session.info[_DEFERRED] = True
    try:
        yield
    finally:
        del session.info[_DEFERRED]


class SqlAlchemyUnitOfWork(AbstractUnitOfWork):
    def __init__(self, session: Session) -> None:
        self._session = session

    def commit(self) -> None:
        if self._session.info.get(_DEFERRED):
            self._session.flush()
        else:
            self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
