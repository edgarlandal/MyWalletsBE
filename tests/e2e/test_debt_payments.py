"""Abonos, anulaciones y saldo a favor: si un cambio altera el comportamiento, se ve aquí."""

from uuid import uuid4

from fastapi.testclient import TestClient
from tests.fakes import TODAY

API = "/api/v1"


def with_key(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "Idempotency-Key": uuid4().hex}


def create_card(client: TestClient, headers: dict[str, str], balance: str) -> dict:
    response = client.post(
        f"{API}/cards",
        json={
            "name": "NU",
            "credit_limit": "50000",
            "current_balance": balance,
            "statement_day": 5,
            "due_day": 25,
        },
        headers=with_key(headers),
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


def create_account(client: TestClient, headers: dict[str, str], balance: str) -> str:
    response = client.post(
        f"{API}/accounts", json={"name": "Cheques", "opening_balance": balance}, headers=headers
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def pay(
    client: TestClient, headers: dict[str, str], card_id: str, amount: str, **extra: str
) -> dict:
    response = client.post(
        f"{API}/cards/{card_id}/payments",
        json={"amount": amount, "paid_on": str(TODAY), **extra},
        headers=with_key(headers),
    )
    assert response.status_code == 201, response.text
    return dict(response.json())


def void(client: TestClient, headers: dict[str, str], card_id: str, payment_id: str) -> None:
    response = client.post(
        f"{API}/cards/{card_id}/payments/{payment_id}/void",
        json={"reason": "error"},
        headers=headers,
    )
    assert response.status_code == 204, response.text


def state(client: TestClient, headers: dict[str, str], card_id: str) -> tuple[str, str, str]:
    """(deuda, saldo a favor, estado)."""
    body = client.get(f"{API}/cards/{card_id}", headers=headers).json()
    return body["current_balance"], body["credit_balance"], body["status"]


def account_balance(client: TestClient, headers: dict[str, str]) -> str:
    return str(client.get(f"{API}/accounts", headers=headers).json()[0]["balance"])


def test_partial_payment_lowers_debt_and_void_restores_it(client, auth_headers):
    card_id = create_card(client, auth_headers, "1000")["id"]

    payment = pay(client, auth_headers, card_id, "300")
    after_payment = state(client, auth_headers, card_id)
    void(client, auth_headers, card_id, payment["id"])

    assert after_payment == ("700.00", "0.00", "active")
    assert state(client, auth_headers, card_id) == ("1000.00", "0.00", "active")


def test_full_payment_settles_debt_and_void_reactivates_it(client, auth_headers):
    card_id = create_card(client, auth_headers, "1000")["id"]

    payment = pay(client, auth_headers, card_id, "1000")
    after_payment = state(client, auth_headers, card_id)
    void(client, auth_headers, card_id, payment["id"])

    assert after_payment == ("0.00", "0.00", "settled")
    assert state(client, auth_headers, card_id) == ("1000.00", "0.00", "active")


def test_update_payment_amount_moves_debt_and_source_account(client, auth_headers):
    card_id = create_card(client, auth_headers, "1000")["id"]
    account_id = create_account(client, auth_headers, "5000")
    payment = pay(client, auth_headers, card_id, "300", source_account_id=account_id)
    after_payment = account_balance(client, auth_headers)

    updated = client.patch(
        f"{API}/cards/{card_id}/payments/{payment['id']}",
        json={"amount": "450"},
        headers=auth_headers,
    )

    assert updated.status_code == 200, updated.text
    assert after_payment == "4700.00"
    assert account_balance(client, auth_headers) == "4550.00"
    assert state(client, auth_headers, card_id) == ("550.00", "0.00", "active")


def test_payment_without_funds_changes_nothing(client, auth_headers):
    card_id = create_card(client, auth_headers, "1000")["id"]
    account_id = create_account(client, auth_headers, "100")

    response = client.post(
        f"{API}/cards/{card_id}/payments",
        json={"amount": "300", "paid_on": str(TODAY), "source_account_id": account_id},
        headers=with_key(auth_headers),
    )

    assert response.status_code == 409
    assert account_balance(client, auth_headers) == "100.00"
    assert state(client, auth_headers, card_id) == ("1000.00", "0.00", "active")


def test_overpaid_payment_void_restores_debt_without_credit(client, auth_headers):
    card_id = create_card(client, auth_headers, "100")["id"]

    payment = pay(client, auth_headers, card_id, "150")
    void(client, auth_headers, card_id, payment["id"])

    assert payment["overpayment_amount"] == "50.00"
    assert state(client, auth_headers, card_id) == ("100.00", "0.00", "active")


def test_overpayment_becomes_credit_balance_immediately(client, auth_headers):
    card_id = create_card(client, auth_headers, "100")["id"]

    pay(client, auth_headers, card_id, "150")

    assert state(client, auth_headers, card_id) == ("0.00", "50.00", "settled")


def test_overpayments_accumulate_credit_balance(client, auth_headers):
    card_id = create_card(client, auth_headers, "100")["id"]

    pay(client, auth_headers, card_id, "150")
    pay(client, auth_headers, card_id, "20")

    assert state(client, auth_headers, card_id) == ("0.00", "70.00", "settled")
