from fastapi.testclient import TestClient

API = "/api/v1"


def create_account(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        f"{API}/accounts",
        json={"name": "Nómina", "opening_balance": "1000.00", "annual_rate": "0.10"},
        headers=headers,
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_accounts_crud_and_yield(client: TestClient, auth_headers: dict[str, str]) -> None:
    account_id = create_account(client, auth_headers)

    patched = client.patch(
        f"{API}/accounts/{account_id}", json={"name": "Principal"}, headers=auth_headers
    )
    listed = client.get(f"{API}/accounts", headers=auth_headers)
    yield_ = client.get(f"{API}/accounts/{account_id}/yield?days=365", headers=auth_headers)

    assert patched.json()["name"] == "Principal"
    assert [a["id"] for a in listed.json()] == [account_id]
    assert yield_.json()["estimated_yield"] == "100.00"


def test_transactions_and_dashboard(client: TestClient, auth_headers: dict[str, str]) -> None:
    account_id = create_account(client, auth_headers)

    created = client.post(
        f"{API}/transactions",
        json={"account_id": account_id, "kind": "expense", "amount": "250", "description": "Renta"},
        headers=auth_headers,
    )
    listed = client.get(f"{API}/transactions", headers=auth_headers)
    adjusted = client.post(
        f"{API}/accounts/{account_id}/balance-adjustments",
        json={"balance": "800", "note": "estado de cuenta"},
        headers=auth_headers,
    )
    dashboard = client.get(f"{API}/dashboard/summary", headers=auth_headers)

    assert created.status_code == 201
    assert len(listed.json()) == 1
    assert adjusted.json()["balance"] == "800.00"
    assert dashboard.json()["account_count"] == "1"
    assert dashboard.json()["cash_balance"] == "800.00"


def test_expense_over_balance_returns_conflict(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    account_id = create_account(client, auth_headers)

    response = client.post(
        f"{API}/transactions",
        json={"account_id": account_id, "kind": "expense", "amount": "5000", "description": "x"},
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert set(response.json()) == {"code", "message", "fields", "request_id"}


def test_unknown_account_returns_not_found(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{API}/accounts/00000000-0000-0000-0000-000000000000/yield", headers=auth_headers
    )

    assert response.status_code == 404
    assert response.json()["message"] == "Cuenta no encontrada"


def test_accounts_without_token_returns_unauthorized(client: TestClient) -> None:
    assert client.get(f"{API}/accounts").status_code == 401
