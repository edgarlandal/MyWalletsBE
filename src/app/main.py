from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.modules.finance.presentation.router import router as finance_router
from app.modules.identity.presentation.router import router as identity_router
from app.modules.liabilities.presentation.cards_router import router as cards_router
from app.modules.liabilities.presentation.debts_router import router as debts_router
from app.modules.liabilities.presentation.router import internal_router as liability_internal_router
from app.modules.liabilities.presentation.router import (
    notification_router as liability_notification_router,
)
from app.modules.monthly_payments.presentation.router import router as monthly_payments_router
from app.modules.receivables.presentation.router import router as receivables_router
from app.shared.infrastructure.database import engine

settings = get_settings()
configure_logging(settings.log_level)
app = FastAPI(
    title=settings.app_name, version="0.1.0", description="API de finanzas personales en MXN"
)
register_exception_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-Request-ID",
        "X-Service-Token",
    ],
)
app.include_router(identity_router, prefix=settings.api_v1_prefix)
app.include_router(finance_router, prefix=settings.api_v1_prefix)
app.include_router(cards_router, prefix=settings.api_v1_prefix)
app.include_router(debts_router, prefix=settings.api_v1_prefix)
app.include_router(liability_notification_router, prefix=settings.api_v1_prefix)
app.include_router(liability_internal_router, prefix=settings.api_v1_prefix)
app.include_router(monthly_payments_router, prefix=settings.api_v1_prefix)
app.include_router(receivables_router, prefix=settings.api_v1_prefix)


@app.middleware("http")
async def attach_request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health/live", tags=["Operación"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["Operación"])
def readiness() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}
