from uuid import UUID

from app.modules.receivables.domain.entities import Receivable
from app.modules.receivables.domain.exceptions import ReceivableNotFoundError
from app.modules.receivables.domain.repositories import ReceivableRepository


def require_receivable(
    repository: ReceivableRepository, user_id: UUID, receivable_id: UUID
) -> Receivable:
    receivable = repository.get(user_id, receivable_id)
    if receivable is None:
        raise ReceivableNotFoundError
    return receivable
