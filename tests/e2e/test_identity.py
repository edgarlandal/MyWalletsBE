from fastapi.testclient import TestClient

CREDENTIALS = {"email": "Ana@Example.com", "password": "una-clave-segura"}


def test_register_login_me_happy_path(client: TestClient) -> None:
    registered = client.post("/api/v1/auth/register", json=CREDENTIALS)
    login = client.post("/api/v1/auth/login", json=CREDENTIALS)
    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"}
    )

    assert registered.status_code == 201
    assert registered.json()["email"] == "ana@example.com"
    assert login.status_code == 200
    assert me.json()["id"] == registered.json()["id"]


def test_register_duplicate_email_returns_conflict(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)

    response = client.post("/api/v1/auth/register", json=CREDENTIALS)

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert response.json()["message"] == "El correo ya está registrado"


def test_login_wrong_password_returns_unauthorized(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)

    response = client.post(
        "/api/v1/auth/login", json={**CREDENTIALS, "password": "otra-clave-mala"}
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_invalid_token_returns_unauthorized(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer basura"})

    assert response.status_code == 401
    assert response.json()["message"] == "Token inválido o expirado"
