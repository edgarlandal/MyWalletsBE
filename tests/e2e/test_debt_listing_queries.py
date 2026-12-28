"""El listado no debe bloquear deudas ni repetir consultas por cada una (con Postgres real)."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date

import pytest
from sqlalchemy import Engine, event, text

from app.modules.liabilities.infrastructure.clock import SystemClock

API = "/api/v1"
NEXT_MONTH = date(2027, 2, 10)


@contextmanager
def recorded_sql(engine: Engine) -> Iterator[list[str]]:
    statements: list[str] = []

    def record(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


def create_card(client, headers, number: int) -> str:
    body = {"name": f"T{number}", "credit_limit": "50000", "statement_day": 5, "due_day": 25}
    response = client.post(
        f"{API}/cards", json=body, headers={**headers, "Idempotency-Key": f"tarjeta-{number}"}
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_list_cards_adds_at_most_one_query_per_card_and_never_locks(
    pg_client, pg_engine, pg_auth_headers
):
    create_card(pg_client, pg_auth_headers, 1)
    with recorded_sql(pg_engine) as one_card:
        pg_client.get(f"{API}/cards", headers=pg_auth_headers)
    for number in range(2, 6):
        create_card(pg_client, pg_auth_headers, number)

    with recorded_sql(pg_engine) as five_cards:
        response = pg_client.get(f"{API}/cards", headers=pg_auth_headers)

    assert response.json()["total"] == 5
    assert len(five_cards) - len(one_card) <= 4
    assert not [sql for sql in five_cards if "FOR UPDATE" in sql]


def test_list_cycles_query_count_does_not_grow_with_cycles(
    pg_client, pg_engine, pg_auth_headers, monkeypatch
):
    card = create_card(pg_client, pg_auth_headers, 1)
    url = f"{API}/cards/{card}/cycles"
    with recorded_sql(pg_engine) as one_cycle:
        pg_client.get(url, headers=pg_auth_headers)
    monkeypatch.setattr(SystemClock, "today", lambda _self, _timezone: NEXT_MONTH)
    pg_client.get(f"{url}/current", headers=pg_auth_headers)

    with recorded_sql(pg_engine) as two_cycles:
        response = pg_client.get(url, headers=pg_auth_headers)

    assert len(response.json()["items"]) == 2
    assert len(two_cycles) == len(one_cycle)


def test_simultaneous_listings_create_the_missing_cycle_once(
    pg_client, pg_engine, pg_auth_headers, monkeypatch: pytest.MonkeyPatch
):
    create_card(pg_client, pg_auth_headers, 1)
    monkeypatch.setattr(SystemClock, "today", lambda _self, _timezone: NEXT_MONTH)

    with ThreadPoolExecutor(8) as pool:
        responses = list(
            pool.map(lambda _: pg_client.get(f"{API}/cards", headers=pg_auth_headers), range(8))
        )

    assert [r.status_code for r in responses] == [200] * 8
    assert {r.json()["items"][0]["current_cycle"]["statement_date"] for r in responses} == {
        "2027-02-05"
    }
    with pg_engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM billing_cycles")) == 2
