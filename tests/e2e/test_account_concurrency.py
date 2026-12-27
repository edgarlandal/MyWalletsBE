"""Cambios simultáneos sobre una misma cuenta; requieren los bloqueos de fila de Postgres."""

import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

API = "/api/v1"
LOCK_TIMEOUT_SECONDS = 10


def create_account(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        f"{API}/accounts", json={"name": "Nómina", "opening_balance": "1000"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def wait_until_blocked(engine: Engine) -> None:
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    query = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    while time.monotonic() < deadline:
        with engine.connect() as connection:
            if connection.scalar(query):
                return
        time.sleep(0.02)
    raise AssertionError("La solicitud nunca esperó el bloqueo de la cuenta")


def test_concurrent_incomes_all_reach_the_balance(pg_client, pg_auth_headers):
    account_id = create_account(pg_client, pg_auth_headers)
    body = {"account_id": account_id, "kind": "income", "amount": "10", "description": "x"}

    def add_income(_: int) -> int:
        return pg_client.post(
            f"{API}/transactions", json=body, headers=pg_auth_headers
        ).status_code

    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(add_income, range(40)))
    accounts = pg_client.get(f"{API}/accounts", headers=pg_auth_headers).json()

    assert codes == [201] * 40
    assert Decimal(accounts[0]["balance"]) == Decimal("1400.00")


def test_adjustment_records_the_balance_left_by_a_concurrent_change(
    pg_client, pg_auth_headers, pg_engine
):
    account_id = create_account(pg_client, pg_auth_headers)

    with ThreadPoolExecutor(1) as pool, pg_engine.connect() as other:
        other.execute(text("UPDATE accounts SET balance = balance + 100"))
        pending = pool.submit(
            pg_client.post,
            f"{API}/accounts/{account_id}/balance-adjustments",
            json={"balance": "500", "note": "corte"},
            headers=pg_auth_headers,
        )
        wait_until_blocked(pg_engine)
        other.commit()
        response = pending.result(timeout=LOCK_TIMEOUT_SECONDS)
    movements = pg_client.get(f"{API}/transactions", headers=pg_auth_headers).json()

    assert response.json()["balance"] == "500.00"
    assert movements[0]["description"] == "Conciliación: corte (saldo anterior 1100.00)"
