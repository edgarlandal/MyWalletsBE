from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from app.modules.monthly_payments.domain.months import add_months, month_start

API = "/api/v1"
MP = f"{API}/monthly-payments"
TODAY = date.today()
NEXT_MONTH = add_months(month_start(TODAY), 1).strftime("%Y-%m")
CARD = {
    "name": "NU",
    "credit_limit": "50000",
    "current_balance": "10000",
    "statement_day": 5,
    "due_day": 25,
    "monthly_payment": "2000",
}


def setup_card_and_account(client: TestClient, headers: dict[str, str]) -> tuple[str, str]:
    card = client.post(
        f"{API}/cards", json=CARD, headers={**headers, "Idempotency-Key": f"card-{uuid4()}"}
    )
    account = client.post(
        f"{API}/accounts", json={"name": "Cheques", "opening_balance": "5000"}, headers=headers
    )
    assert card.status_code == 201, card.text
    assert account.status_code == 201, account.text
    return card.json()["id"], account.json()["id"]


def debt_state(client: TestClient, headers: dict[str, str], card_id: str) -> tuple[str, str]:
    body = client.get(f"{API}/cards/{card_id}", headers=headers).json()
    return body["current_balance"], body["monthly_payment"]


def balance(client: TestClient, headers: dict[str, str]) -> str:
    return str(client.get(f"{API}/accounts", headers=headers).json()[0]["balance"])


def purchase(client, headers, card_id, total="1200", term=3):
    return client.post(
        f"{MP}/plans/purchase",
        json={
            "debt_id": card_id,
            "description": "Televisión",
            "total": total,
            "term_months": term,
            "purchase_date": str(TODAY),
        },
        headers=headers,
    )


def test_purchase_plan_flow_updates_debt_and_account(client, auth_headers):
    card_id, account_id = setup_card_and_account(client, auth_headers)

    created = purchase(client, auth_headers, card_id)
    after_create = debt_state(client, auth_headers, card_id)
    installment = created.json()["installments"][0]
    paid = client.post(
        f"{MP}/installments/{installment['id']}/payment",
        json={"paid_on": str(TODAY), "source_account_id": account_id},
        headers=auth_headers,
    )
    after_pay = (debt_state(client, auth_headers, card_id), balance(client, auth_headers))
    unpaid = client.delete(f"{MP}/installments/{installment['id']}/payment", headers=auth_headers)
    after_unpay = (debt_state(client, auth_headers, card_id), balance(client, auth_headers))

    assert created.status_code == 201, created.text
    assert created.json()["total_to_pay"] == "1200.00"
    assert installment["month"] == NEXT_MONTH
    assert after_create == ("11200.00", "2400.00")
    assert paid.status_code == 200, paid.text
    assert paid.json()["installments"][0]["status"] == "paid"
    assert after_pay == (("10800.00", "2400.00"), "4600.00")
    assert unpaid.status_code == 204
    assert after_unpay == (("11200.00", "2400.00"), "5000.00")


def test_pay_month_endpoint_pays_all_rows(client, auth_headers):
    card_id, account_id = setup_card_and_account(client, auth_headers)
    purchase(client, auth_headers, card_id, total="1200")
    purchase(client, auth_headers, card_id, total="300")

    response = client.post(
        f"{MP}/debts/{card_id}/months/{NEXT_MONTH}/payment",
        json={"paid_on": str(TODAY), "source_account_id": account_id},
        headers=auth_headers,
    )

    assert response.status_code == 200, response.text
    assert len(response.json()) == 2
    assert balance(client, auth_headers) == "4500.00"
    assert debt_state(client, auth_headers, card_id)[0] == "11000.00"


def test_calendar_endpoint_returns_months(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)
    purchase(client, auth_headers, card_id, total="1200", term=2)
    last = add_months(month_start(TODAY), 3).strftime("%Y-%m")

    response = client.get(
        f"{MP}/calendar", params={"from": NEXT_MONTH, "to": last}, headers=auth_headers
    )

    months = response.json()
    assert response.status_code == 200, response.text
    assert months[0]["month"] == NEXT_MONTH
    assert len(months) == 3
    assert months[0]["total"] == "600.00"
    assert months[0]["debts"][0]["debt_name"] == "NU"
    assert months[2]["total"] == "0.00"


def test_manual_plan_edit_and_cancel(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)
    created = client.post(
        f"{MP}/plans/manual",
        json={
            "debt_id": card_id,
            "description": "Acuerdo",
            "installments": [{"month": NEXT_MONTH, "amount": "500"}],
        },
        headers=auth_headers,
    ).json()

    edited = client.patch(
        f"{MP}/installments/{created['installments'][0]['id']}",
        json={"amount": "650", "month": NEXT_MONTH},
        headers=auth_headers,
    )
    cancelled = client.delete(f"{MP}/plans/{created['id']}", headers=auth_headers)
    listed = client.get(f"{MP}/plans", params={"status": "cancelled"}, headers=auth_headers)

    assert edited.json()["installments"][0]["amount"] == "650.00"
    assert cancelled.status_code == 204
    assert [p["id"] for p in listed.json()] == [created["id"]]
    assert debt_state(client, auth_headers, card_id) == ("10000.00", "2000.00")


def test_deferral_over_debt_returns_422_error_format(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)

    response = client.post(
        f"{MP}/plans/deferral",
        json={
            "debt_id": card_id,
            "description": "Diferido",
            "principal": "20000",
            "term_months": 6,
            "charge_type": "percent",
            "charge_value": "3",
        },
        headers=auth_headers,
    )

    assert response.status_code == 422
    assert response.json()["message"] == "No puedes diferir más que tu deuda total"
    assert "code" in response.json()


def test_request_with_unknown_field_is_rejected(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)

    response = client.post(
        f"{MP}/plans/purchase",
        json={
            "debt_id": card_id,
            "description": "TV",
            "total": "100",
            "term_months": 1,
            "purchase_date": str(TODAY),
            "user_id": str(uuid4()),
        },
        headers=auth_headers,
    )

    assert response.status_code == 422


def test_other_user_installment_returns_404(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)
    installment_id = purchase(client, auth_headers, card_id).json()["installments"][0]["id"]
    other = {"email": "otro@example.com", "password": "otra-clave-segura"}
    client.post(f"{API}/auth/register", json=other)
    token = client.post(f"{API}/auth/login", json=other).json()["access_token"]

    response = client.post(
        f"{MP}/installments/{installment_id}/payment",
        json={"paid_on": str(TODAY)},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_invalid_month_format_returns_422(client, auth_headers):
    response = client.get(
        f"{MP}/calendar", params={"from": "2027-13", "to": "2027-01"}, headers=auth_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_monthly_payments_without_token_returns_401(client):
    assert client.get(f"{MP}/plans").status_code == 401


def test_old_installment_endpoint_is_gone(client, auth_headers):
    card_id, _ = setup_card_and_account(client, auth_headers)

    response = client.get(f"{API}/cards/{card_id}/installment-plans", headers=auth_headers)

    assert response.status_code in {404, 405}
