"""Every failure must reach the client as the same JSON envelope."""
from fastapi import APIRouter
from fastapi.testclient import TestClient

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
