"""Endpoints de Me deben: quién le debe al usuario, cuánto y abonos."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.core.idempotency import IdempotencyDep
from app.modules.auth.public_api import CurrentUserDep
from app.modules.receivables.application.dtos import CreateReceivableInput
from app.modules.receivables.presentation.dependencies import (
    CreateDep,
    DeleteDep,
    ListDep,
    RegisterPaymentDep,
)
from app.modules.receivables.presentation.schemas import (
    ReceivableCreateRequest,
    ReceivableListResponse,
    ReceivablePaymentRequest,
    ReceivableResponse,
)

router = APIRouter(prefix="/receivables", tags=["Me deben"])


@router.get("", status_code=status.HTTP_200_OK)
def list_receivables(user: CurrentUserDep, use_case: ListDep) -> ReceivableListResponse:
    """Registros y `total_pending`; el front lo resta de la deuda total."""
    return ReceivableListResponse.model_validate(use_case.execute(user.id))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_receivable(
    body: ReceivableCreateRequest,
    user: CurrentUserDep,
    use_case: CreateDep,
    idempotency: IdempotencyDep,
) -> ReceivableResponse:
    data = CreateReceivableInput(user.id, body.debtor, body.reason, body.amount)
    return idempotency.once(user.id, body, ReceivableResponse, lambda: use_case.execute(data))


@router.post("/{receivable_id}/payments", status_code=status.HTTP_200_OK)
def register_payment(
    receivable_id: UUID,
    body: ReceivablePaymentRequest,
    user: CurrentUserDep,
    use_case: RegisterPaymentDep,
    idempotency: IdempotencyDep,
) -> ReceivableResponse:
    return idempotency.once(
        user.id,
        body,
        ReceivableResponse,
        lambda: use_case.execute(user.id, receivable_id, body.amount),
    )


@router.delete("/{receivable_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_receivable(receivable_id: UUID, user: CurrentUserDep, use_case: DeleteDep) -> Response:
    use_case.execute(user.id, receivable_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
