"""Reintentar un alta con la misma Idempotency-Key no la repite (con Postgres real)."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from tests.fakes import TODAY

API = "/api/v1"
MONTH = TODAY.strftime("%Y-%m")


@pytest.fixture
def send(pg_client, pg_auth_headers):
    def _send(path: str, body: dict, key: str | None = None):
        headers = {**pg_auth_headers, **({"Idempotency-Key": key} if key else {})}
        return pg_client.post(f"{API}{path}", json=body, headers=headers)

    return _send


@pytest.fixture
def read(pg_client, pg_auth_headers):
    return lambda path: pg_client.get(f"{API}{path}", headers=pg_auth_headers).json()


@pytest.fixture
def ids(send) -> dict[str, str]:
    account = send("/accounts", {"name": "Nómina", "opening_balance": "1000"})
    receivable = send("/receivables", {"debtor": "Luis", "amount": "500"})
    debt = send(
        "/debts",
        {"name": "Auto", "kind": "auto_loan", "current_balance": "9000"},
        uuid4().hex,
    )
    return {
        "account": account.json()["id"],
        "receivable": receivable.json()["id"],
        "debt": debt.json()["id"],
    }


def income(ids: dict[str, str], amount: str = "100") -> dict:
    return {
        "account_id": ids["account"], "kind": "income", "amount": amount, "description": "x"
    }


PLAN = {"description": "Plan", "term_months": 3, "first_month": MONTH}
CREATES = [
    ("/accounts", {"name": "Otra", "opening_balance": "5"}, "/accounts"),
    ("/transactions", {"kind": "income", "amount": "100", "description": "x"}, "/transactions"),
    (
        "/accounts/{account}/balance-adjustments",
        {"balance": "50", "note": "banco"},
        "/transactions",
    ),
    ("/receivables", {"debtor": "Eva", "amount": "20"}, "/receivables"),
    ("/receivables/{receivable}/payments", {"amount": "100"}, "/receivables"),
    (
        "/monthly-payments/plans/manual",
        {"description": "Plan", "installments": [{"month": MONTH, "amount": "10"}]},
        "/monthly-payments/plans",
    ),
    (
        "/monthly-payments/plans/purchase",
        {**PLAN, "total": "300", "purchase_date": str(TODAY)},
        "/monthly-payments/plans",
    ),
    (
        "/monthly-payments/plans/deferral",
        {**PLAN, "principal": "300", "charge_type": "amount", "charge_value": "0"},
        "/monthly-payments/plans",
    ),
]


@pytest.mark.parametrize(("path", "body", "listing"), CREATES, ids=[c[0] for c in CREATES])
def test_retry_with_same_key_returns_the_first_response_once(
    send, read, ids, path, body, listing
):
    path = path.format(**ids)
    if path == "/transactions":
        body = {**body, "account_id": ids["account"]}
    if "plans" in path:
        body = {**body, "debt_id": ids["debt"]}

    first = send(path, body, "reintento-1")
    after_first = read(listing)
    retry = send(path, body, "reintento-1")

    assert first.is_success, first.text
    assert (retry.status_code, retry.json()) == (first.status_code, first.json())
    assert read(listing) == after_first


def test_simultaneous_retries_move_money_once(send, read, ids):
    with ThreadPoolExecutor(8) as pool:
        responses = list(
            pool.map(lambda _: send("/transactions", income(ids), "doble-clic"), range(8))
        )

    assert [r.status_code for r in responses] == [201] * 8
    assert len({r.json()["id"] for r in responses}) == 1
    assert read("/accounts")[0]["balance"] == "1100.00"


def test_key_reused_with_other_data_or_path_is_a_conflict(send, read, ids):
    send("/transactions", income(ids), "misma-clave")

    other_data = send("/transactions", income(ids, "7"), "misma-clave")
    other_path = send("/receivables", {"debtor": "Eva", "amount": "20"}, "misma-clave")

    assert (other_data.status_code, other_path.status_code) == (409, 409)
    assert read("/accounts")[0]["balance"] == "1100.00"


def test_failed_request_does_not_consume_its_key(send, ids):
    expense = {**income(ids, "1050"), "kind": "expense"}

    rejected = send("/transactions", expense, "sin-fondos")
    send("/transactions", income(ids))
    retried = send("/transactions", expense, "sin-fondos")

    assert (rejected.status_code, retried.status_code) == (409, 201)


def test_without_key_every_request_counts(send, read, ids):
    send("/transactions", income(ids))
    send("/transactions", income(ids))

    assert read("/accounts")[0]["balance"] == "1200.00"


def test_keys_belong_to_each_user(pg_client, send):
    credentials = {"email": "otra@example.com", "password": "una-clave-segura"}
    pg_client.post(f"{API}/auth/register", json=credentials)
    token = pg_client.post(f"{API}/auth/login", json=credentials).json()["access_token"]
    body = {"debtor": "Eva", "amount": "20"}

    mine = send("/receivables", body, "clave-comun")
    theirs = pg_client.post(
        f"{API}/receivables",
        json=body,
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "clave-comun"},
    )

    assert theirs.status_code == 201
    assert theirs.json()["id"] != mine.json()["id"]
