import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from tests.fakes import TODAY

from app.main import app
from app.modules.auth.infrastructure.login_throttle import InMemoryLoginThrottle
from app.modules.auth.presentation.dependencies import (
    get_login_throttle,
    get_register_throttle,
    new_register_throttle,
)
from app.modules.liabilities.infrastructure.clock import SystemClock
from app.modules.monthly_payments.infrastructure.clock import MexicoCityClock
from app.shared.infrastructure.base_model import Base
from app.shared.infrastructure.database import get_db


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SystemClock, "today", lambda _self, _timezone: TODAY)
    monkeypatch.setattr(MexicoCityClock, "today", lambda _self: TODAY)


def _client(engine: Engine) -> Iterator[TestClient]:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db() -> Iterator[Session]:
        with factory() as session:
            yield session

    # Contadores nuevos por test.
    throttle, register_throttle = InMemoryLoginThrottle(), new_register_throttle()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_login_throttle] = lambda: throttle
    app.dependency_overrides[get_register_throttle] = lambda: register_throttle
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    # shortcut: SQLite en memoria; bloqueos y largos de texto se prueban con pg_client.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield from _client(engine)
    engine.dispose()


@pytest.fixture
def pg_engine() -> Iterator[Engine]:
    """Postgres real en un esquema temporal: nunca toca las tablas que ya existan."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Define TEST_DATABASE_URL (ver README) para las pruebas con Postgres")
    schema = f"test_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


@pytest.fixture
def pg_client(pg_engine: Engine) -> Iterator[TestClient]:
    yield from _client(pg_engine)


def _login(client: TestClient) -> dict[str, str]:
    credentials = {"email": "ana@example.com", "password": "una-clave-segura"}
    client.post("/api/v1/auth/register", json=credentials)
    token = client.post("/api/v1/auth/login", json=credentials).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    return _login(client)


@pytest.fixture
def pg_auth_headers(pg_client: TestClient) -> dict[str, str]:
    return _login(pg_client)
