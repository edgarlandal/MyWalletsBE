"""Endpoints de notificaciones del módulo de pasivos.

Las rutas de tarjetas viven en ``cards_router`` y las de deudas en ``debts_router``.
"""

import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.modules.liabilities.infrastructure.persistence.models import DebtRecord
from app.modules.liabilities.presentation.common import (
    CurrentUser,
    DbSession,
    UseCases,
    build_use_cases,
    liability_errors,
)
from app.modules.liabilities.presentation.schemas import NotificationRead, NotificationSnooze

notification_router = APIRouter(prefix="/notifications", tags=["Notificaciones"])
internal_router = APIRouter(prefix="/internal/notifications", tags=["Operación interna"])


@notification_router.get("")
def list_notifications(service: UseCases, user: CurrentUser) -> dict[str, object]:
    items = service.notifications(user.id)
    return {
        "items": [NotificationRead.model_validate(item, from_attributes=True) for item in items]
    }


@notification_router.post("/{notification_id}/read", status_code=204)
def mark_notification_read(notification_id: UUID, service: UseCases, user: CurrentUser) -> Response:
    with liability_errors():
        service.mark_notification_read(user.id, notification_id)
        return Response(status_code=204)


@notification_router.post("/{notification_id}/snooze", status_code=204)
def snooze_notification(
    notification_id: UUID, payload: NotificationSnooze, service: UseCases, user: CurrentUser
) -> Response:
    with liability_errors():
        service.snooze_notification(user.id, notification_id, payload.snoozed_until)
        return Response(status_code=204)


@internal_router.post("/generate")
def generate_notifications(
    db: DbSession,
    service_token: Annotated[str | None, Header(alias="X-Service-Token")] = None,
) -> dict[str, int]:
    expected = get_settings().internal_service_token
    if not expected:
        raise HTTPException(503, "La generación interna no está configurada")
    if service_token is None or not secrets.compare_digest(service_token, expected):
        raise HTTPException(401, "Credencial de servicio inválida")
    service = build_use_cases(db)
    user_ids = db.scalars(select(DebtRecord.user_id).distinct()).all()
    return {"created": sum(service.generate_notifications(user_id) for user_id in user_ids)}
