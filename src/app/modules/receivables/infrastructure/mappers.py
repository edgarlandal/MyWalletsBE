from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.infrastructure.models import ReceivableModel


def to_entity(model: ReceivableModel) -> Receivable:
    return Receivable(
        user_id=model.user_id,
        debtor=model.debtor,
        reason=model.reason,
        amount=model.amount,
        paid_amount=model.paid_amount,
        id=model.id,
        created_at=model.created_at,
    )


def to_model(entity: Receivable) -> ReceivableModel:
    return ReceivableModel(
        id=entity.id,
        user_id=entity.user_id,
        debtor=entity.debtor,
        reason=entity.reason,
        amount=entity.amount,
        paid_amount=entity.paid_amount,
        created_at=entity.created_at,
    )
