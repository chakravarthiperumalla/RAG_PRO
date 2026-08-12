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


def test_login_timing_does_not_reveal_whether_the_account_exists(client: TestClient) -> None:
    """An unknown email must not answer measurably faster than a wrong password.

    Both paths must run bcrypt. Without the dummy-hash equaliser the unknown
    account returns roughly an order of magnitude sooner.
    """
    import time

    client.post(REGISTER, json=_payload("real@b.com"))

    def _elapsed(email: str) -> float:
        samples = []
        for _ in range(3):
            started = time.perf_counter()
            response = client.post(LOGIN, json={"email": email, "password": "WrongPass!"})
            samples.append(time.perf_counter() - started)
            assert response.status_code == 401
        return min(samples)

    known = _elapsed("real@b.com")
    unknown = _elapsed("ghost@b.com")

    # Generous bound: this catches "bcrypt was skipped entirely", not jitter.
    assert unknown > known / 3, (
        f"unknown-email login was far faster ({unknown:.4f}s vs {known:.4f}s), "
        "which lets an attacker enumerate registered accounts"
    )


def test_wrong_password_and_unknown_email_return_identical_bodies(client: TestClient) -> None:
    client.post(REGISTER, json=_payload("real2@b.com"))

    wrong = client.post(LOGIN, json={"email": "real2@b.com", "password": "WrongPass!"})
    unknown = client.post(LOGIN, json={"email": "ghost2@b.com", "password": "WrongPass!"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_each_route_is_registered_exactly_once(client: TestClient) -> None:
    """create_app() mounts the routers; the fixture must not mount them again."""
    paths = [route.path for route in client.app.routes]
    for path in ("/api/auth/register", "/api/auth/login", "/api/auth/me"):
        assert paths.count(path) == 1, f"{path} is registered {paths.count(path)} times"
