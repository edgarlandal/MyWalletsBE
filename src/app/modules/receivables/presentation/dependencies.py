"""Cableado de los casos de uso de Me deben con sus adaptadores."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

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
from app.modules.receivables.infrastructure.repositories import SqlAlchemyReceivableRepository
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]


def get_list(session: SessionDep) -> ListReceivablesUseCase:
    return ListReceivablesUseCase(SqlAlchemyReceivableRepository(session))


def get_create(session: SessionDep) -> CreateReceivableUseCase:
    return CreateReceivableUseCase(
        SqlAlchemyReceivableRepository(session), SqlAlchemyUnitOfWork(session)
    )


def get_register_payment(session: SessionDep) -> RegisterPaymentUseCase:
    return RegisterPaymentUseCase(
        SqlAlchemyReceivableRepository(session), SqlAlchemyUnitOfWork(session)
    )


def get_delete(session: SessionDep) -> DeleteReceivableUseCase:
    return DeleteReceivableUseCase(
        SqlAlchemyReceivableRepository(session), SqlAlchemyUnitOfWork(session)
    )


ListDep = Annotated[ListReceivablesUseCase, Depends(get_list)]
CreateDep = Annotated[CreateReceivableUseCase, Depends(get_create)]
RegisterPaymentDep = Annotated[RegisterPaymentUseCase, Depends(get_register_payment)]
DeleteDep = Annotated[DeleteReceivableUseCase, Depends(get_delete)]
