import logging
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import Base, engine
from app.modules.finance import models as finance_models  # noqa: F401
from app.modules.finance.router import router as finance_router
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.identity.router import router as identity_router
from app.modules.liabilities.infrastructure.persistence import models as liability_models  # noqa: F401
from app.modules.liabilities.presentation.cards_router import router as cards_router
from app.modules.liabilities.presentation.debts_router import router as debts_router
from app.modules.liabilities.presentation.router import internal_router as liability_internal_router
from app.modules.liabilities.presentation.router import (
    notification_router as liability_notification_router,
)

settings = get_settings()
logging.basicConfig(
    level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
app = FastAPI(
    title=settings.app_name, version="0.1.0", description="API de finanzas personales en MXN"
)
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


@app.middleware("http")
async def attach_request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
async def http_error_response(request: Request, error: HTTPException) -> JSONResponse:
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    codes = {
        404: "not_found",
        409: "conflict",
        422: "validation_error",
        429: "rate_limited",
        401: "unauthorized",
        403: "forbidden",
    }
    return JSONResponse(
        status_code=error.status_code,
        content={
            "code": codes.get(error.status_code, "request_error"),
            "message": str(error.detail),
            "fields": [],
            "request_id": request_id,
        },
        headers={**(error.headers or {}), "X-Request-ID": request_id},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_response(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    fields = [
        {
            "field": ".".join(str(part) for part in item["loc"] if part != "body"),
            "message": item["msg"],
        }
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "code": "validation_error",
            "message": "La solicitud contiene datos inválidos",
            "fields": fields,
            "request_id": request_id,
        },
        headers={"X-Request-ID": request_id},
    )


@app.on_event("startup")
def create_development_schema() -> None:
    # Solo bootstrap local; despliegues deben aplicar Alembic explícitamente.
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)


@app.get("/health/live", tags=["Operación"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["Operación"])
def readiness() -> dict[str, str]:
    from sqlalchemy import text

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}
