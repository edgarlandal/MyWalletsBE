from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

API = "/api/v1"
TODAY = str(date.today())
CARD = {
    "name": "NU",
    "credit_limit": "50000",
    "current_balance": "10000",
    "statement_day": 5,
    "due_day": 25,
    "monthly_payment": "2000",
}
LOAN = {
    "name": "Auto",
    "kind": "auto_loan",
    "original_amount": "200000",
    "current_balance": "150000",
    "monthly_payment": "5000",
    "ordinary_rate": "0.12",
    "ordinary_rate_unit": "annual",
    "ordinary_rate_type": "nominal",
    "ordinary_rate_valid_from": "2026-01-01",
    "term_months": 48,
    "payments_made": 12,
    "amortization_method": "fixed_payment",
    "next_due_date": str(date.today() + timedelta(days=10)),
}


def with_key(headers: dict[str, str], key: str) -> dict[str, str]:
    return {**headers, "Idempotency-Key": f"idem-key-{key}"}


def create(client: TestClient, headers: dict[str, str], path: str, body: dict, key: str) -> dict:
    response = client.post(f"{API}/{path}", json=body, headers=with_key(headers, key))
    assert response.status_code == 201, response.text
    return dict(response.json())


def test_card_lifecycle_with_payment_from_account(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    account = client.post(
        f"{API}/accounts", json={"name": "Cheq", "opening_balance": "5000"}, headers=auth_headers
    ).json()["id"]
    card = create(client, auth_headers, "cards", CARD, "0001")
    cycle = card["current_cycle"]

    replay = client.post(f"{API}/cards", json=CARD, headers=with_key(auth_headers, "0001"))
    statement = client.put(
        f"{API}/cards/{card['id']}/cycles/{cycle['id']}/statement",
        json={
            "statement_balance": "10000",
            "minimum_payment": "500",
            "no_interest_payment": "8000",
        },
        headers=auth_headers,
    )
    payment = client.post(
        f"{API}/cards/{card['id']}/payments",
        json={"amount": "600", "paid_on": TODAY, "source_account_id": account},
        headers=with_key(auth_headers, "0002"),
    )
    after_payment = client.get(f"{API}/accounts", headers=auth_headers).json()[0]["balance"]
    voided = client.post(
        f"{API}/cards/{card['id']}/payments/{payment.json()['id']}/void",
        json={"reason": "error"},
        headers=auth_headers,
    )
    after_void = client.get(f"{API}/accounts", headers=auth_headers).json()[0]["balance"]

    assert card["available_credit"] == "40000.00"
    assert replay.json()["id"] == card["id"]
    assert statement.json()["status"] in {"open_to_pay", "partially_paid", "upcoming"}
    assert payment.status_code == 201
    assert (after_payment, voided.status_code, after_void) == ("4400.00", 204, "5000.00")


def test_card_rules_return_domain_errors(client: TestClient, auth_headers: dict[str, str]) -> None:
    card = create(client, auth_headers, "cards", CARD, "0010")

    reused_key = client.post(
        f"{API}/cards", json={**CARD, "name": "Otro"}, headers=with_key(auth_headers, "0010")
    )
    stale = client.patch(
        f"{API}/cards/{card['id']}",
        json={"name": "x", "expected_version": 99},
        headers=auth_headers,
    )
    future = client.post(
        f"{API}/cards/{card['id']}/payments",
        json={"amount": "1", "paid_on": str(date.today() + timedelta(days=3))},
        headers=with_key(auth_headers, "0011"),
    )
    wrong_scope = client.get(f"{API}/debts/{card['id']}", headers=auth_headers)

    assert (reused_key.status_code, stale.status_code) == (409, 409)
    assert future.status_code == 422
    assert future.json()["message"] == "La fecha de pago no puede ser futura"
    assert wrong_scope.status_code == 404
    assert wrong_scope.json()["message"] == "Recurso no encontrado"


def test_card_settings(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    card_id = create(client, auth_headers, "cards", CARD, "0020")["id"]

    defaults = client.get(f"{API}/cards/{card_id}/reminder-settings", headers=auth_headers)
    saved = client.put(
        f"{API}/cards/{card_id}/reminder-settings",
        json={"statement_offsets": [3, 0], "due_offsets": [1]},
        headers=auth_headers,
    )
    calendar = client.get(f"{API}/cards/{card_id}/payment-calendar", headers=auth_headers)

    assert defaults.json()["statement_offsets"] == [7, 3, 1, 0]
    assert saved.json()["statement_offsets"] == [3, 0]
    assert calendar.json()["days_until_due"] >= 0


def test_loan_amortization_and_listing(client: TestClient, auth_headers: dict[str, str]) -> None:
    loan_id = create(client, auth_headers, "debts", LOAN, "0030")["id"]

    schedule = client.get(f"{API}/debts/{loan_id}/amortization", headers=auth_headers).json()
    listed = client.get(f"{API}/debts?kind=auto_loan", headers=auth_headers).json()
    no_calendar = client.post(
        f"{API}/debts/{loan_id}/payments",
        json={"amount": "5000", "paid_on": TODAY},
        headers=with_key(auth_headers, "0031"),
    )
    archived = client.post(f"{API}/debts/{loan_id}/archive", headers=auth_headers)

    assert len(schedule["items"]) == 36
    assert schedule["items"][-1]["remaining_balance"] == "0"
    assert listed["total"] == 1
    assert no_calendar.status_code == 422
    assert archived.status_code == 204


@pytest.fixture
def service_token(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(get_settings(), "internal_service_token", "svc-token-123")
    return "svc-token-123"


def test_notifications_generate_read_and_snooze(
    client: TestClient, auth_headers: dict[str, str], service_token: str
) -> None:
    create(client, auth_headers, "cards", CARD, "0040")

    rejected = client.post(
        f"{API}/internal/notifications/generate", headers={"X-Service-Token": "bad"}
    )
    generated = client.post(
        f"{API}/internal/notifications/generate", headers={"X-Service-Token": service_token}
    )
    items = client.get(f"{API}/notifications", headers=auth_headers).json()["items"]
    missing = client.post(
        f"{API}/notifications/00000000-0000-0000-0000-000000000000/read", headers=auth_headers
    )

    assert rejected.status_code == 401
    assert generated.json()["created"] == len(items)
    assert missing.status_code == 404
    if items:
        notification = items[0]["id"]
        read = client.post(f"{API}/notifications/{notification}/read", headers=auth_headers)
        snoozed = client.post(
            f"{API}/notifications/{notification}/snooze",
            json={"snoozed_until": str(date.today() + timedelta(days=2))},
            headers=auth_headers,
        )
        assert (read.status_code, snoozed.status_code) == (204, 204)


def summary(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.get(f"{API}/debts/summary", headers=headers)
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_debts_summary_without_debts_returns_empty(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    result = summary(client, auth_headers)

    assert result["currency"] == "MXN"
    assert result["total_balance"] == "0.00"
    assert result["counts"] == {"cards": 0, "loans": 0, "overdue": 0, "missing_statement": 0}
    assert result["cards"]["utilization"] is None
    assert result["next_due"] is None
    assert result["upcoming"] == []


def test_debts_summary_totals_ignore_archived_and_other_users(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    card = create(client, auth_headers, "cards", CARD, "s001")
    create(client, auth_headers, "cards", {**CARD, "name": "Sin estado"}, "s002")
    create(client, auth_headers, "debts", LOAN, "s003")
    archived = create(client, auth_headers, "debts", {**LOAN, "name": "Vieja"}, "s004")
    client.post(f"{API}/debts/{archived['id']}/archive", headers=auth_headers)
    client.put(
        f"{API}/cards/{card['id']}/cycles/{card['current_cycle']['id']}/statement",
        json={
            "statement_balance": "10000",
            "minimum_payment": "500",
            "no_interest_payment": "8000",
        },
        headers=auth_headers,
    )
    credentials = {"email": "otro@example.com", "password": "una-clave-segura"}
    client.post(f"{API}/auth/register", json=credentials)
    token = client.post(f"{API}/auth/login", json=credentials).json()["access_token"]

    result = summary(client, auth_headers)
    other = summary(client, {"Authorization": f"Bearer {token}"})

    assert result["counts"] == {"cards": 2, "loans": 1, "overdue": 0, "missing_statement": 1}
    assert result["total_balance"] == "170000.00"
    assert result["cards"]["total_credit_limit"] == "100000.00"
    assert result["cards"]["utilization"] == "0.2000"
    assert result["loans"]["monthly_payment_total"] == "5000.00"
    assert result["this_period"]["loan_payments_total"] == "5000.00"
    assert other["counts"]["cards"] == 0


def test_debts_summary_without_token_returns_unauthorized(client: TestClient) -> None:
    assert client.get(f"{API}/debts/summary").status_code == 401
