"""Registration, login, identity, and the isolation guarantees around them."""
from fastapi.testclient import TestClient

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
ME = "/api/auth/me"


def _payload(email: str = "a@b.com") -> dict[str, str]:
    return {"email": email, "password": "Str0ngPass!", "full_name": "Alice"}


def test_register_returns_a_token(client: TestClient) -> None:
    response = client.post(REGISTER, json=_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "a@b.com"


def test_password_never_appears_in_any_response(client: TestClient) -> None:
    response = client.post(REGISTER, json=_payload())
    assert "Str0ngPass!" not in response.text
    assert "password" not in response.json()["user"]


def test_duplicate_email_is_rejected(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(REGISTER, json=_payload())
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_weak_password_is_rejected(client: TestClient) -> None:
    response = client.post(REGISTER, json={"email": "a@b.com", "password": "abc", "full_name": "A"})
    assert response.status_code == 422


def test_malformed_email_is_rejected(client: TestClient) -> None:
    response = client.post(
        REGISTER, json={"email": "not-an-email", "password": "Str0ngPass!", "full_name": "A"}
    )
    assert response.status_code == 422


def test_login_succeeds_with_correct_credentials(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(LOGIN, json={"email": "a@b.com", "password": "Str0ngPass!"})
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_fails_with_wrong_password(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(LOGIN, json={"email": "a@b.com", "password": "WrongPass!"})
    assert response.status_code == 401


def test_login_for_unknown_email_gives_the_same_error(client: TestClient) -> None:
    response = client.post(LOGIN, json={"email": "ghost@b.com", "password": "Str0ngPass!"})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Incorrect email or password."


def test_me_requires_a_token(client: TestClient) -> None:
    assert client.get(ME).status_code == 401


def test_me_rejects_a_garbage_token(client: TestClient) -> None:
    response = client.get(ME, headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401


def test_me_returns_the_authenticated_user(auth_client: TestClient) -> None:
    response = auth_client.get(ME)
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"
