"""Handlers HTTP globales; conservan el contrato de error actual del frontend."""

import logging
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError

from app.shared.domain.exceptions import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitedError,
    UnauthenticatedError,
    ValidationError,
)

logger = logging.getLogger(__name__)
UNIQUE_VIOLATION = "23505"  # SQLSTATE de PostgreSQL

HTTP_CODES = {
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    409: "conflict",
    422: "validation_error",
    429: "rate_limited",
}


DOMAIN_STATUS: dict[type[DomainError], int] = {
    NotFoundError: 404,
    ConflictError: 409,
    ValidationError: 422,
    PermissionDeniedError: 403,
    UnauthenticatedError: 401,
    RateLimitedError: 429,
}


def request_id_for(request: Request) -> str:
    """Id único por solicitud: el cuerpo del error y el encabezado deben coincidir."""
    if not hasattr(request.state, "request_id"):
        request.state.request_id = request.headers.get("X-Request-ID") or str(uuid4())
    return str(request.state.request_id)


async def http_error_response(request: Request, error: HTTPException) -> JSONResponse:
    request_id = request_id_for(request)
    return JSONResponse(
        status_code=error.status_code,
        content={
            "code": HTTP_CODES.get(error.status_code, "request_error"),
            "message": str(error.detail),
            "fields": [],
            "request_id": request_id,
        },
        headers={**(error.headers or {}), "X-Request-ID": request_id},
    )


async def validation_error_response(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    request_id = request_id_for(request)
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


async def domain_error_response(request: Request, error: DomainError) -> JSONResponse:
    status = next((code for kind, code in DOMAIN_STATUS.items() if isinstance(error, kind)), 400)
    headers = {"WWW-Authenticate": "Bearer"} if isinstance(error, UnauthenticatedError) else None
    return await http_error_response(request, HTTPException(status, error.message, headers))


async def data_error_response(request: Request, error: DataError) -> JSONResponse:
    """Valores que la base no puede guardar (NUL, fuera de rango o demasiado largos)."""
    # Sin str(error): incluye los datos financieros enviados.
    logger.warning("Dato rechazado por la base: %s", type(error.orig).__name__)
    return await http_error_response(
        request, HTTPException(422, "Algún valor es demasiado grande o contiene texto inválido")
    )


async def integrity_error_response(request: Request, error: IntegrityError) -> JSONResponse:
    """Dos solicitudes simultáneas crearon lo mismo; cualquier otra violación es un bug (500)."""
    if getattr(error.orig, "sqlstate", None) != UNIQUE_VIOLATION:
        raise error
    return await http_error_response(
        request, HTTPException(409, "El registro ya existe; actualiza y vuelve a intentar")
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.exception_handler(DomainError)(domain_error_response)
    app.exception_handler(DataError)(data_error_response)
    app.exception_handler(IntegrityError)(integrity_error_response)
    app.exception_handler(HTTPException)(http_error_response)
    app.exception_handler(RequestValidationError)(validation_error_response)
