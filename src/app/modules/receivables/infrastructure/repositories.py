from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.domain.repositories import ReceivableRepository
from app.modules.receivables.infrastructure.mappers import to_entity, to_model
from app.modules.receivables.infrastructure.models import ReceivableModel


class SqlAlchemyReceivableRepository(ReceivableRepository):
    """Registros de Me deben en PostgreSQL; nunca hace commit."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _model(self, user_id: UUID, receivable_id: UUID) -> ReceivableModel | None:
        return self._session.scalar(
            select(ReceivableModel).where(
                ReceivableModel.id == receivable_id, ReceivableModel.user_id == user_id
            )
        )

    def add(self, receivable: Receivable) -> None:
        self._session.add(to_model(receivable))
        self._session.flush()

    def save(self, receivable: Receivable) -> None:
        model = self._model(receivable.user_id, receivable.id)
        if model is None:
            self.add(receivable)
            return
        model.paid_amount = receivable.paid_amount
        self._session.flush()

    def get(self, user_id: UUID, receivable_id: UUID) -> Receivable | None:
        # FOR UPDATE: dos abonos simultáneos no pueden pasarse de lo pendiente.
        model = self._session.scalar(
            select(ReceivableModel)
            .where(ReceivableModel.id == receivable_id, ReceivableModel.user_id == user_id)
            .with_for_update()
        )
        return to_entity(model) if model else None

    def list_for_user(self, user_id: UUID) -> list[Receivable]:
        models = self._session.scalars(
            select(ReceivableModel)
            .where(ReceivableModel.user_id == user_id)
            .order_by(ReceivableModel.created_at.desc())
        )
        return [to_entity(model) for model in models]

    def delete(self, receivable: Receivable) -> None:
        model = self._model(receivable.user_id, receivable.id)
        if model is not None:
            self._session.delete(model)
            self._session.flush()
