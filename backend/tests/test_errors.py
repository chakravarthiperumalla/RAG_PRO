"""Every failure must reach the client as the same JSON envelope."""
from fastapi import APIRouter, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.exceptions import DocumentParseError, LLMError, NotFoundError
from main import create_app

app = create_app()
probe = APIRouter()


@probe.get("/_probe/notfound")
async def _notfound() -> None:
    raise NotFoundError("Document 42 not found")


@probe.get("/_probe/parse")
async def _parse() -> None:
    raise DocumentParseError("Corrupt PDF", details={"filename": "broken.pdf"})


@probe.get("/_probe/llm")
async def _llm() -> None:
    raise LLMError("Groq unreachable")


@probe.get("/_probe/boom")
async def _boom() -> None:
    raise RuntimeError("unexpected internal failure with secret=hunter2")


class _Credentials(BaseModel):
    email: str
    password: str = Field(min_length=8)


@probe.post("/_probe/validate")
async def _validate(payload: _Credentials) -> dict[str, str]:
    return {"email": payload.email}


@probe.get("/_probe/httpexception")
async def _httpexception() -> None:
    raise HTTPException(status_code=418, detail="I am a teapot")


app.include_router(probe)
client = TestClient(app, raise_server_exceptions=False)


def test_health_is_open() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_not_found_envelope() -> None:
    response = client.get("/_probe/notfound")
    assert response.status_code == 404
    body = response.json()["error"]
    assert body["code"] == "not_found"
    assert body["message"] == "Document 42 not found"


def test_parse_error_carries_details() -> None:
    response = client.get("/_probe/parse")
    assert response.status_code == 422
    assert response.json()["error"]["details"]["filename"] == "broken.pdf"


def test_llm_failure_is_503_not_a_fabricated_answer() -> None:
    response = client.get("/_probe/llm")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_error"


def test_unexpected_errors_do_not_leak_internals() -> None:
    response = client.get("/_probe/boom")
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert "hunter2" not in response.text


def test_http_exception_uses_the_same_envelope() -> None:
    response = client.get("/_probe/httpexception")
    assert response.status_code == 418
    body = response.json()
    assert "error" in body, "HTTPException must not return FastAPI's {'detail': ...} shape"
    assert body["error"]["message"] == "I am a teapot"
    assert body["error"]["code"] == "http_418"


def test_unknown_route_uses_the_same_envelope() -> None:
    response = client.get("/definitely-not-a-route")
    assert response.status_code == 404
    assert "error" in response.json()


def test_validation_error_uses_the_envelope() -> None:
    response = client.post("/_probe/validate", json={"email": "a@b.com", "password": "short"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "request_validation_error"
    assert body["error"]["details"]["errors"], "the field location should still be reported"


def test_validation_error_never_echoes_the_submitted_password() -> None:
    """A rejected password must not come back in the response body."""
    response = client.post(
        "/_probe/validate", json={"email": "a@b.com", "password": "hunter2"}
    )
    assert response.status_code == 422
    assert "hunter2" not in response.text
    for error in response.json()["error"]["details"]["errors"]:
        assert "input" not in error
        assert "ctx" not in error


def test_validation_error_still_identifies_the_offending_field() -> None:
    response = client.post("/_probe/validate", json={"email": "a@b.com", "password": "short"})
    errors = response.json()["error"]["details"]["errors"]
    assert any("password" in str(error.get("loc", "")) for error in errors)
