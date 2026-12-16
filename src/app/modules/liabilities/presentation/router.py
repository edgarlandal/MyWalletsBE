"""Endpoints de notificaciones del módulo de pasivos.

Las rutas de tarjetas viven en ``cards_router`` y las de deudas en ``debts_router``.
"""

import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Response, status

from app.core.config import get_settings
from app.modules.liabilities.presentation.common import CurrentUser
from app.modules.liabilities.presentation.dependencies import (
    GenerateNotificationsDep,
    ListNotificationsDep,
    MarkNotificationReadDep,
    SnoozeNotificationDep,
)
from app.modules.liabilities.presentation.schemas import NotificationRead, NotificationSnooze

notification_router = APIRouter(prefix="/notifications", tags=["Notificaciones"])
internal_router = APIRouter(prefix="/internal/notifications", tags=["Operación interna"])


@notification_router.get("")
def list_notifications(use_case: ListNotificationsDep, user: CurrentUser) -> dict[str, object]:
    items = use_case.execute(user.id)
    return {
        "items": [NotificationRead.model_validate(item, from_attributes=True) for item in items]
    }


@notification_router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_notification_read(
    notification_id: UUID, use_case: MarkNotificationReadDep, user: CurrentUser
) -> Response:
    use_case.execute(user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@notification_router.post("/{notification_id}/snooze", status_code=status.HTTP_204_NO_CONTENT)
def snooze_notification(
    notification_id: UUID,
    payload: NotificationSnooze,
    use_case: SnoozeNotificationDep,
    user: CurrentUser,
) -> Response:
    use_case.execute(user.id, notification_id, payload.snoozed_until)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@internal_router.post("/generate")
def generate_notifications(
    use_case: GenerateNotificationsDep,
    service_token: Annotated[str | None, Header(alias="X-Service-Token")] = None,
) -> dict[str, int]:
    expected = get_settings().internal_service_token
    if not expected:
        raise HTTPException(503, "La generación interna no está configurada")
    if service_token is None or not secrets.compare_digest(service_token, expected):
        raise HTTPException(401, "Credencial de servicio inválida")
    return {"created": use_case.execute()}
