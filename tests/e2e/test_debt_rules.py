"""Reglas de la fase 5 de la auditoría: saldo a favor, vencidos, archivadas y recordatorios."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from tests.fakes import TODAY

from app.core.config import get_settings
from app.modules.liabilities.infrastructure.clock import SystemClock

API = "/api/v1"
CARD = {"name": "NU", "credit_limit": "50000", "statement_day": 5, "due_day": 25}
LOAN = {"name": "Auto", "kind": "auto_loan", "current_balance": "1000", "monthly_payment": "100"}
NEXT_CYCLE = date(2027, 2, 10)  # corte del 5 de febrero; el pago del 25 de enero ya venció


class Api:
    def __init__(self, client, headers) -> None:
        self.client, self.headers = client, headers

    def call(self, method: str, path: str, expected: int, body: dict | None = None):
        headers = {**self.headers, "Idempotency-Key": uuid4().hex}
        response = self.client.request(method, f"{API}{path}", json=body, headers=headers)
        assert response.status_code == expected, response.text
        return response.json() if response.content else None

    def card(self, **extra: object) -> dict:
        return self.call("POST", "/cards", 201, {**CARD, **extra})

    def loan(self, **extra: object) -> dict:
        return self.call("POST", "/debts", 201, {**LOAN, **extra})

    def pay(self, card: dict, amount: str, expected: int = 201):
        body = {"amount": amount, "paid_on": str(TODAY)}
        return self.call("POST", f"/cards/{card['id']}/payments", expected, body)

    def apply(self, card: dict, amount: str, expected: int = 200):
        cycle = card["current_cycle"]["id"]
        path = f"/cards/{card['id']}/credit-balance/apply?cycle_id={cycle}"
        return self.call("POST", path, expected, {"amount": amount})

    def void(self, card: dict, payment_id: str, expected: int = 204):
        path = f"/cards/{card['id']}/payments/{payment_id}/void"
        return self.call("POST", path, expected, {"reason": "error"})

    def money(self, card: dict) -> tuple[str, str]:
        """(deuda, saldo a favor)."""
        body = self.call("GET", f"/cards/{card['id']}", 200)
        return body["current_balance"], body["credit_balance"]

    def applied_id(self, card: dict) -> str:
        items = self.call("GET", f"/cards/{card['id']}/payments", 200)["items"]
        return next(p["id"] for p in items if p["kind"] == "credit_apply")


@pytest.fixture
def api(client, auth_headers) -> Api:
    return Api(client, auth_headers)


def at(monkeypatch, day: date) -> None:
    monkeypatch.setattr(SystemClock, "today", lambda _self, _timezone: day)


# --- Saldo a favor (3 y 4) ---


def test_initial_credit_survives_payments_and_applications(api):
    card = api.card(current_balance="1000", credit_balance="200")

    api.pay(card, "100")
    after_payment = api.money(card)
    api.apply(card, "150")

    assert after_payment == ("900.00", "200.00")
    assert api.money(card) == ("750.00", "50.00")


def overpaid_card_with_used_credit(api) -> tuple[dict, dict]:
    """Paga 150 sobre 100 y usa los 50 a favor contra una compra nueva."""
    card = api.card(current_balance="100")
    payment = api.pay(card, "150")
    api.call("PATCH", f"/cards/{card['id']}", 200, {"current_balance": "80"})
    api.apply(card, "50")
    return card, payment


def test_void_payment_with_used_excess_is_rejected_until_its_application_is_voided(api):
    card, payment = overpaid_card_with_used_credit(api)

    rejected = api.void(card, payment["id"], 409)
    unchanged = api.money(card)
    api.void(card, api.applied_id(card))
    api.void(card, payment["id"])

    assert "saldo a favor" in rejected["message"]
    assert unchanged == ("30.00", "0.00")
    assert api.money(card) == ("180.00", "0.00")


def test_lowering_a_payment_with_used_excess_is_rejected(api):
    card, payment = overpaid_card_with_used_credit(api)

    api.call("PATCH", f"/cards/{card['id']}/payments/{payment['id']}", 409, {"amount": "10"})

    assert api.money(card) == ("30.00", "0.00")


def test_credit_application_can_be_voided_but_not_edited(api):
    card = api.card(current_balance="1000", credit_balance="200")
    api.apply(card, "150")
    applied = api.applied_id(card)

    api.call("PATCH", f"/cards/{card['id']}/payments/{applied}", 409, {"amount": "10"})
    before_void = api.money(card)
    api.void(card, applied)

    assert before_void == ("850.00", "50.00")
    assert api.money(card) == ("1000.00", "200.00")


# --- Archivadas y liquidadas (14) ---


def test_archived_card_rejects_payments_and_stays_archived_when_voiding(api):
    card = api.card(current_balance="1000", credit_balance="200")
    payment = api.pay(card, "100")
    api.call("POST", f"/cards/{card['id']}/archive", 204)

    api.pay(card, "100", 409)
    api.apply(card, "50", 409)
    api.void(card, payment["id"])

    assert api.call("GET", f"/cards/{card['id']}", 200)["status"] == "archived"


def test_debt_is_settled_only_with_zero_balance(api):
    loan = api.loan(monthly_payment="0")
    path = f"/debts/{loan['id']}"

    api.call("PATCH", path, 422, {"status": "settled"})
    settled = api.call("PATCH", path, 200, {"status": "settled", "current_balance": "0"})
    reopened = api.call("PATCH", path, 200, {"current_balance": "50"})

    assert (settled["status"], reopened["status"]) == ("settled", "active")


# --- Préstamos sin día de corte (9) ---


def test_loan_past_its_due_date_is_overdue_until_the_date_moves(api):
    loan = api.loan(next_due_date=str(TODAY - timedelta(days=2)))
    late = api.call("GET", "/debts/summary", 200)

    moved = api.call(
        "PATCH", f"/debts/{loan['id']}", 200, {"next_due_date": str(TODAY + timedelta(days=28))}
    )

    assert loan["overdue"] is True
    assert late["counts"]["overdue"] == 1
    assert late["next_due"]["days_until_due"] == -2
    assert (moved["overdue"], moved["days_until_due"]) == (False, 28)
    assert api.call("GET", "/debts/summary", 200)["counts"]["overdue"] == 0


@pytest.mark.parametrize(
    ("due", "balance"), [(TODAY, "1000"), (TODAY - timedelta(days=2), "0")]
)
def test_loan_due_today_or_without_balance_is_not_overdue(api, due, balance):
    loan = api.loan(next_due_date=str(due), current_balance=balance, monthly_payment="0")

    assert loan["overdue"] is False


# --- Atrasos de ciclos anteriores (16) ---


def card_with_statement(api) -> dict:
    card = api.card(current_balance="10000")
    api.call(
        "PUT",
        f"/cards/{card['id']}/cycles/{card['current_cycle']['id']}/statement",
        200,
        {"statement_balance": "10000", "minimum_payment": "500", "no_interest_payment": "8000"},
    )
    return card


def test_previous_cycle_stays_overdue_until_its_minimum_is_covered(api, monkeypatch):
    card = card_with_statement(api)
    at(monkeypatch, NEXT_CYCLE)

    listed = api.call("GET", "/cards", 200)["items"][0]
    summary = api.call("GET", "/debts/summary", 200)
    api.pay(card, "499")
    still_late = api.call("GET", f"/cards/{card['id']}", 200)
    api.pay(card, "1")
    covered = api.call("GET", f"/cards/{card['id']}", 200)

    assert listed["overdue"] is True
    assert [c["id"] for c in listed["overdue_cycles"]] == [card["current_cycle"]["id"]]
    assert listed["current_cycle"]["statement_date"] == "2027-02-05"
    assert summary["counts"]["overdue"] == 1
    assert summary["next_due"]["due_date"] == "2027-01-25"
    assert summary["next_due"]["minimum_remaining"] == "500.00"
    assert still_late["overdue"] is True
    assert (covered["overdue"], covered["overdue_cycles"]) == (False, [])


def test_previous_cycle_covered_on_time_is_not_overdue(api, monkeypatch):
    card = card_with_statement(api)
    api.pay(card, "500")
    at(monkeypatch, NEXT_CYCLE)

    assert api.call("GET", f"/cards/{card['id']}", 200)["overdue"] is False


# --- Recordatorios (15) ---


def test_snoozed_notification_is_hidden_until_its_date(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "internal_service_token", "svc-token-123")
    api.card(current_balance="1000")
    due_soon = date(2027, 1, 24)
    at(monkeypatch, due_soon)
    api.client.post(
        f"{API}/internal/notifications/generate", headers={"X-Service-Token": "svc-token-123"}
    )
    notice = api.call("GET", "/notifications", 200)["items"][0]["id"]

    until = due_soon + timedelta(days=2)
    api.call("POST", f"/notifications/{notice}/snooze", 204, {"snoozed_until": str(until)})
    hidden = api.call("GET", "/notifications", 200)["items"]
    at(monkeypatch, until)
    shown = api.call("GET", "/notifications", 200)["items"]

    assert hidden == []
    assert [item["id"] for item in shown] == [notice]


# --- Ajustes y campos (20) ---


def test_debt_returns_every_captured_field(api):
    captured = {
        "timezone": "America/Tijuana",
        "ordinary_rate": "0.12000000",
        "ordinary_rate_unit": "annual",
        "ordinary_rate_type": "nominal",
        "ordinary_rate_valid_from": "2026-01-01",
        "late_rate": "0.24000000",
        "late_rate_unit": "annual",
        "late_rate_type": "nominal",
        "late_rate_valid_from": "2026-01-01",
        "cat": "0.30000000",
        "term_months": 48,
        "amortization_method": "fixed_payment",
        "payments_made": 12,
        "start_date": "2026-01-01",
    }

    loan = api.loan(**captured)

    assert {name: loan[name] for name in captured} == captured


def test_voided_payment_returns_its_reason(api):
    card = api.card(current_balance="1000")
    api.void(card, api.pay(card, "100")["id"])

    item = api.call("GET", f"/cards/{card['id']}/payments", 200)["items"][0]

    assert (item["status"], item["void_reason"]) == ("voided", "error")


def test_account_balance_is_only_adjusted_by_reconciling(api):
    account = api.call("POST", "/accounts", 201, {"name": "Cheques", "opening_balance": "100"})
    body = {"account_id": account["id"], "kind": "adjustment", "amount": "5", "description": "x"}

    api.call("POST", "/transactions", 422, body)
    adjusted = api.call(
        "POST",
        f"/accounts/{account['id']}/balance-adjustments",
        200,
        {"balance": "5", "note": "banco"},
    )

    assert adjusted["balance"] == "5.00"
