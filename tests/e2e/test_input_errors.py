"""Entradas que antes terminaban en 500; con Postgres, que sí valida largos, rangos y NUL."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fakes import TODAY

from app.core.config import get_settings

API = "/api/v1"
CARD = {"name": "NU", "credit_limit": "50000", "statement_day": 5, "due_day": 25}
LOAN = {"name": "Auto", "kind": "auto_loan", "current_balance": "1000"}
HUGE = "9999999999999999.99"


def with_key(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**headers, "Idempotency-Key": key or uuid4().hex}


@pytest.fixture
def debt_id(pg_client: TestClient, pg_auth_headers: dict[str, str]) -> str:
    response = pg_client.post(f"{API}/debts", json=LOAN, headers=with_key(pg_auth_headers))
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


@pytest.fixture
def account_id(pg_client: TestClient, pg_auth_headers: dict[str, str]) -> str:
    response = pg_client.post(
        f"{API}/accounts", json={"name": "Nómina", "opening_balance": HUGE}, headers=pg_auth_headers
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def assert_unprocessable(response) -> None:
    assert response.status_code == 422, response.text
    assert response.json()["code"] == "validation_error"


@pytest.mark.parametrize("timezone", ["/etc/passwd", "../x", "America", " ", "", "No/Existe"])
def test_create_card_invalid_timezone(pg_client, pg_auth_headers, timezone):
    assert_unprocessable(
        pg_client.post(
            f"{API}/cards", json={**CARD, "timezone": timezone}, headers=with_key(pg_auth_headers)
        )
    )


@pytest.mark.parametrize("extra", [{"next_due_date": "9999-12-01"}, {"payments_made": 10**12}])
def test_create_loan_out_of_range_values(pg_client, pg_auth_headers, extra):
    assert_unprocessable(
        pg_client.post(f"{API}/debts", json={**LOAN, **extra}, headers=with_key(pg_auth_headers))
    )


def test_update_debt_null_status(pg_client, pg_auth_headers, debt_id):
    assert_unprocessable(
        pg_client.patch(f"{API}/debts/{debt_id}", json={"status": None}, headers=pg_auth_headers)
    )


@pytest.mark.parametrize(
    ("amount", "description"), [("1", "a\u0000b"), ("1", "a\ud800b"), (HUGE, "excede la columna")]
)
def test_create_transaction_unstorable_values(
    pg_client, pg_auth_headers, account_id, amount, description
):
    body = {
        "account_id": account_id,
        "kind": "income",
        "amount": amount,
        "description": description,
    }

    # json.dumps escapa NUL y surrogates; el cliente no puede codificarlos en UTF-8.
    response = pg_client.post(
        f"{API}/transactions",
        content=json.dumps(body),
        headers={**pg_auth_headers, "Content-Type": "application/json"},
    )

    assert_unprocessable(response)


def test_adjustment_note_accepts_its_limit_and_rejects_more(pg_client, pg_auth_headers, account_id):
    url = f"{API}/accounts/{account_id}/balance-adjustments"

    longest = pg_client.post(
        url, json={"balance": HUGE, "note": "x" * 189}, headers=pg_auth_headers
    )
    too_long = pg_client.post(
        url, json={"balance": HUGE, "note": "x" * 190}, headers=pg_auth_headers
    )

    assert longest.status_code == 200, longest.text
    assert_unprocessable(too_long)


@pytest.mark.parametrize(
    ("kind", "extra"),
    [
        ("purchase", {"total": "100", "purchase_date": str(TODAY), "first_month": "9999-12"}),
        (
            "deferral",
            {
                "principal": "100",
                "charge_type": "amount",
                "charge_value": "0",
                "first_month": "9999-12",
            },
        ),
        (
            "purchase",
            {"total": HUGE, "purchase_date": str(TODAY), "annual_rate": "500", "method": "flat"},
        ),
    ],
)
def test_create_plan_out_of_range(pg_client, pg_auth_headers, debt_id, kind, extra):
    body = {"debt_id": debt_id, "description": "x", "term_months": 12, **extra}

    assert_unprocessable(
        pg_client.post(f"{API}/monthly-payments/plans/{kind}", json=body, headers=pg_auth_headers)
    )


def test_percent_charge_too_large_to_compute(pg_client, pg_auth_headers):
    debt = pg_client.post(
        f"{API}/debts", json={**LOAN, "current_balance": HUGE}, headers=with_key(pg_auth_headers)
    ).json()["id"]
    body = {
        "debt_id": debt,
        "description": "x",
        "term_months": 12,
        "principal": HUGE,
        "charge_type": "percent",
        "charge_value": "99999999999999.9999",
    }

    assert_unprocessable(
        pg_client.post(f"{API}/monthly-payments/plans/deferral", json=body, headers=pg_auth_headers)
    )


def test_huge_offset(pg_client, pg_auth_headers):
    assert_unprocessable(
        pg_client.get(f"{API}/transactions?offset={10**30}", headers=pg_auth_headers)
    )


def test_service_token_with_non_ascii_is_rejected(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "internal_service_token", "svc-token-123")

    response = client.post(
        f"{API}/internal/notifications/generate", headers={"X-Service-Token": "ñ".encode("latin-1")}
    )

    assert response.status_code == 401


def test_simultaneous_registrations_create_one_user(pg_client):
    body = {"email": "ana@example.com", "password": "una-clave-segura"}

    with ThreadPoolExecutor(8) as pool:
        responses = list(
            pool.map(lambda _: pg_client.post(f"{API}/auth/register", json=body), range(8))
        )

    assert sorted(r.status_code for r in responses) == [201] + [409] * 7
    assert {r.json()["code"] for r in responses if r.status_code == 409} == {"conflict"}


def test_simultaneous_creates_with_same_key_return_the_same_debt(pg_client, pg_auth_headers):
    headers = with_key(pg_auth_headers)

    with ThreadPoolExecutor(8) as pool:
        responses = list(
            pool.map(lambda _: pg_client.post(f"{API}/cards", json=CARD, headers=headers), range(8))
        )
    listed = pg_client.get(f"{API}/cards", headers=pg_auth_headers).json()

    assert [r.status_code for r in responses] == [201] * 8
    assert {r.json()["id"] for r in responses} == {listed["items"][0]["id"]}
    assert listed["total"] == 1


@pytest.mark.parametrize("sent", [{}, {"X-Request-ID": "id-del-cliente"}])
def test_error_body_and_header_share_request_id(client, sent):
    response = client.get(f"{API}/accounts", headers=sent)

    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert response.headers["X-Request-ID"] == sent.get(
        "X-Request-ID", response.headers["X-Request-ID"]
    )


@pytest.mark.parametrize(
    "retired", [{"kind": "installment"}, {"installment_plan_id": str(uuid4())}]
)
def test_retired_installment_payments_are_rejected(pg_client, pg_auth_headers, debt_id, retired):
    url = f"{API}/debts/{debt_id}/payments"
    payment = {"amount": "10", "paid_on": str(TODAY), **retired}

    created = pg_client.post(url, json=payment, headers=with_key(pg_auth_headers))
    updated = pg_client.patch(f"{url}/{uuid4()}", json=retired, headers=pg_auth_headers)

    for response in (created, updated):
        assert_unprocessable(response)
        assert [item["field"] for item in response.json()["fields"]] == list(retired)
