from datetime import date

from app.shared.application.unit_of_work import AbstractUnitOfWork

# Día fijo para los e2e: entre el corte (5) y la fecha límite (25) de sus tarjetas.
TODAY = date(2027, 1, 10)


class FakeUnitOfWork(AbstractUnitOfWork):
    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1
