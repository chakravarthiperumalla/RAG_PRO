"""GroqLLM's retry, failure, and re-raise behaviour. No network calls."""
import pytest

from app.core.exceptions import LLMError
from app.rag.llm import GroqLLM


class _Response:
    """Minimal stand-in for the Groq SDK's chat completion response."""

    def __init__(self, content: str | None) -> None:
        message = type("_Message", (), {"content": content})()
        choice = type("_Choice", (), {"message": message})()
        self.choices = [choice]


class _FakeClient:
    """Records calls and replays a scripted sequence of outcomes."""

    def __init__(self, *outcomes: object) -> None:
        self._outcomes = list(outcomes)
        self.calls = 0
        self.chat = type("_Chat", (), {"completions": self})()

    def create(self, **kwargs: object) -> object:
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _llm(client: _FakeClient, monkeypatch: pytest.MonkeyPatch) -> GroqLLM:
    llm = GroqLLM()
    llm._client = client
    monkeypatch.setattr("app.rag.llm._BACKOFF_SECONDS", 0.0)
    return llm


def test_a_successful_call_returns_the_content(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(_Response("Grounded answer [1]."))
    assert _llm(client, monkeypatch).complete("sys", "user") == "Grounded answer [1]."
    assert client.calls == 1


def test_a_transient_failure_is_retried_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(RuntimeError("503 upstream"), _Response("Recovered."))
    assert _llm(client, monkeypatch).complete("sys", "user") == "Recovered."
    assert client.calls == 2


def test_exhausting_every_attempt_raises_llm_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(*[RuntimeError("503 upstream")] * 3)
    with pytest.raises(LLMError):
        _llm(client, monkeypatch).complete("sys", "user")
    assert client.calls == 3, "every attempt should have been used"


def test_a_programming_error_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    """A bug in our code must surface immediately, not be retried as an outage."""
    client = _FakeClient(AttributeError("simulated bug in our own code"))
    with pytest.raises(AttributeError, match="simulated bug"):
        _llm(client, monkeypatch).complete("sys", "user")
    assert client.calls == 1, "a programming error must not be retried"


def test_an_empty_response_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(_Response(""))
    with pytest.raises(LLMError, match="empty"):
        _llm(client, monkeypatch).complete("sys", "user")


def test_a_none_response_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _FakeClient(_Response(None))
    with pytest.raises(LLMError):
        _llm(client, monkeypatch).complete("sys", "user")


def test_the_api_key_never_appears_in_the_raised_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exhausted retry must not leak the credential in its message or details."""
    client = _FakeClient(*[RuntimeError("auth failed for gsk_SECRETKEY123")] * 3)
    llm = _llm(client, monkeypatch)

    with pytest.raises(LLMError) as caught:
        llm.complete("sys", "user")

    rendered = f"{caught.value.message} {caught.value.details}"
    assert "gsk_SECRETKEY123" not in rendered
