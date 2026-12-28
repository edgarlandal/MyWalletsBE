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


def test_logout_revokes_token(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)
    token = client.post("/api/v1/auth/login", json=CREDENTIALS).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    logout = client.post("/api/v1/auth/logout", headers=headers)
    me = client.get("/api/v1/auth/me", headers=headers)
    again = client.post("/api/v1/auth/logout", headers=headers)

    assert logout.status_code == 204
    assert me.status_code == 401
    assert again.status_code == 401


def test_logout_without_token_returns_unauthorized(client: TestClient) -> None:
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 401


def login_headers(client: TestClient, password: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={**CREDENTIALS, "password": password})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_change_password_then_only_new_password_logs_in(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)
    headers = login_headers(client, CREDENTIALS["password"])

    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": CREDENTIALS["password"], "new_password": "otra-clave-segura"},
        headers=headers,
    )
    old_login = client.post("/api/v1/auth/login", json=CREDENTIALS)
    new_login = client.post(
        "/api/v1/auth/login", json={**CREDENTIALS, "password": "otra-clave-segura"}
    )

    assert response.status_code == 204
    assert old_login.status_code == 401
    assert new_login.status_code == 200


def test_change_password_same_password_returns_validation_error(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)

    response = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": CREDENTIALS["password"],
            "new_password": CREDENTIALS["password"],
        },
        headers=login_headers(client, CREDENTIALS["password"]),
    )

    assert response.status_code == 422
    assert response.json()["message"] == "La nueva contraseña debe ser distinta de la actual"


def test_change_password_short_new_password_returns_validation_error(
    client: TestClient,
) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)

    response = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": CREDENTIALS["password"], "new_password": "corta"},
        headers=login_headers(client, CREDENTIALS["password"]),
    )

    assert response.status_code == 422
    assert response.json()["fields"][0]["field"] == "new_password"


def test_change_password_without_token_returns_unauthorized(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/change-password",
        json={"new_password": "otra-clave-segura"},
    )

    assert response.status_code == 401


def test_login_repeated_failures_are_rate_limited(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)
    wrong = {**CREDENTIALS, "password": "otra-clave-mala"}

    codes = [client.post("/api/v1/auth/login", json=wrong).status_code for _ in range(5)]
    blocked = client.post("/api/v1/auth/login", json=CREDENTIALS)

    assert codes == [401] * 5
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"


def me_status(client: TestClient, headers: dict[str, str]) -> int:
    return client.get("/api/v1/auth/me", headers=headers).status_code


def test_change_password_closes_other_sessions_and_keeps_the_current_one(
    client: TestClient,
) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)
    current = login_headers(client, CREDENTIALS["password"])
    other = login_headers(client, CREDENTIALS["password"])

    client.post(
        "/api/v1/auth/change-password",
        json={"current_password": CREDENTIALS["password"], "new_password": "otra-clave-segura"},
        headers=current,
    )
    fresh = login_headers(client, "otra-clave-segura")

    assert [me_status(client, h) for h in (current, other, fresh)] == [200, 401, 200]
    client.post("/api/v1/auth/logout", headers=current)
    assert me_status(client, current) == 401


def test_change_password_wrong_current_password_is_rejected_and_limited(
    client: TestClient,
) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)
    headers = login_headers(client, CREDENTIALS["password"])
    body = {"current_password": "no-es-la-clave", "new_password": "otra-clave-segura"}

    responses = [
        client.post("/api/v1/auth/change-password", json=body, headers=headers) for _ in range(6)
    ]

    # 422 y no 401: el token es válido y el frontend cierra la sesión al recibir 401.
    assert [r.status_code for r in responses] == [422] * 5 + [429]
    assert responses[0].json()["message"] == "La contraseña actual no es correcta"
    assert me_status(client, headers) == 200


def test_register_is_rate_limited_without_blocking_login(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json=CREDENTIALS)

    codes = [
        client.post("/api/v1/auth/register", json=CREDENTIALS).status_code for _ in range(20)
    ]
    login = client.post("/api/v1/auth/login", json=CREDENTIALS)

    assert codes == [409] * 19 + [429]
    assert login.status_code == 200
