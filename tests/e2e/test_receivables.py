from uuid import uuid4

API = "/api/v1/receivables"


def test_receivables_flow(client, auth_headers):
    created = client.post(
        API, json={"debtor": "Juan", "reason": "Préstamo", "amount": "1000"}, headers=auth_headers
    )
    item_id = created.json()["id"]
    client.post(API, json={"debtor": "Venta bici", "amount": "500"}, headers=auth_headers)
    paid = client.post(f"{API}/{item_id}/payments", json={"amount": "300"}, headers=auth_headers)
    listed = client.get(API, headers=auth_headers)
    deleted = client.delete(f"{API}/{item_id}", headers=auth_headers)
    after = client.get(API, headers=auth_headers)

    assert created.status_code == 201, created.text
    assert created.json()["remaining"] == "1000.00"
    assert paid.status_code == 200, paid.text
    assert paid.json() | {"id": None} == {
        "id": None,
        "debtor": "Juan",
        "reason": "Préstamo",
        "amount": "1000.00",
        "paid_amount": "300.00",
        "remaining": "700.00",
        "settled": False,
    }
    assert listed.json()["total_pending"] == "1200.00"
    assert len(listed.json()["items"]) == 2
    assert deleted.status_code == 204
    assert after.json()["total_pending"] == "500.00"


def test_receivable_payment_over_remaining_is_422(client, auth_headers):
    item_id = client.post(
        API, json={"debtor": "Ana", "amount": "100"}, headers=auth_headers
    ).json()["id"]

    response = client.post(
        f"{API}/{item_id}/payments", json={"amount": "100.01"}, headers=auth_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_receivable_create_rejects_bad_body(client, auth_headers):
    response = client.post(
        API, json={"debtor": "", "amount": "0", "user_id": str(uuid4())}, headers=auth_headers
    )

    assert response.status_code == 422


def test_receivable_unknown_is_404(client, auth_headers):
    response = client.delete(f"{API}/{uuid4()}", headers=auth_headers)

    assert response.status_code == 404


def test_receivables_require_auth(client):
    assert client.get(API).status_code == 401
