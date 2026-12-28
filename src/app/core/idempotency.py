"""Dependencia HTTP para que reintentar un POST con la misma clave no lo repita."""

import hashlib
from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.idempotency import run_once


class Idempotency:
    """Sin el encabezado, la solicitud se procesa como siempre."""

    def __init__(
        self,
        request: Request,
        session: Annotated[Session, Depends(get_db)],
        key: Annotated[
            str | None, Header(alias="Idempotency-Key", min_length=8, max_length=128)
        ] = None,
    ) -> None:
        self._path = request.url.path
        self._session = session
        self._key = key

    def once[R: BaseModel](
        self, user_id: UUID, body: BaseModel, response: type[R], action: Callable[[], object]
    ) -> R:
        if self._key is None:
            return response.model_validate(action())
        signature = hashlib.sha256(f"{self._path}\n{body.model_dump_json()}".encode()).hexdigest()
        stored = run_once(
            self._session,
            user_id,
            self._key,
            signature,
            lambda: response.model_validate(action()).model_dump_json(),
        )
        return response.model_validate_json(stored)


IdempotencyDep = Annotated[Idempotency, Depends()]
