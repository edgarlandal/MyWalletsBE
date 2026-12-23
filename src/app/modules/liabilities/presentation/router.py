"""Router del módulo de pasivos: agrupa tarjetas, deudas y notificaciones."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from app.modules.liabilities.presentation.cards_router import router as cards_router
from app.modules.liabilities.presentation.common import CurrentUser
from app.modules.liabilities.presentation.debts_router import router as debts_router
from app.modules.liabilities.presentation.dependencies import (
    GenerateNotificationsDep,
    ListNotificationsDep,
    MarkNotificationReadDep,
    ServiceTokenDep,
    SnoozeNotificationDep,
)
from app.modules.liabilities.presentation.schemas import (
    GenerateNotificationsResponse,
    NotificationListResponse,
    NotificationResponse,
    NotificationSnoozeRequest,
)

notification_router = APIRouter(prefix="/notifications", tags=["Notificaciones"])
internal_router = APIRouter(prefix="/internal/notifications", tags=["Operación interna"])


@notification_router.get("", status_code=status.HTTP_200_OK)
def list_notifications(
    use_case: ListNotificationsDep, user: CurrentUser
) -> NotificationListResponse:
    items = [NotificationResponse.model_validate(n) for n in use_case.execute(user.id)]
    return NotificationListResponse(items=items)


@notification_router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_notification_read(
    notification_id: UUID, use_case: MarkNotificationReadDep, user: CurrentUser
) -> Response:
    use_case.execute(user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notification_router.post("/{notification_id}/snooze", status_code=status.HTTP_204_NO_CONTENT)
def snooze_notification(
    notification_id: UUID,
    payload: NotificationSnoozeRequest,
    use_case: SnoozeNotificationDep,
    user: CurrentUser,
) -> Response:
    use_case.execute(user.id, notification_id, payload.snoozed_until)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@internal_router.post("/generate", status_code=status.HTTP_200_OK)
def generate_notifications(
    use_case: GenerateNotificationsDep, _: ServiceTokenDep
) -> GenerateNotificationsResponse:
    return GenerateNotificationsResponse(created=use_case.execute())


router = APIRouter()
for child in (cards_router, debts_router, notification_router, internal_router):
    router.include_router(child)
