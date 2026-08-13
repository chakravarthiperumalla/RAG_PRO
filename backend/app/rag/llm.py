"""LLM access behind a narrow interface.

The interface exists so the chain can be tested without a network call and so
a Groq outage produces a clear error instead of a fabricated answer.
"""
from __future__ import annotations

import logging
import time
from functools import lru_cache
from typing import TYPE_CHECKING, Optional, Protocol, runtime_checkable

from app.core.config import get_settings
from app.core.exceptions import LLMError

if TYPE_CHECKING:  # typing only; the runtime groq import stays lazy
    from groq import Groq

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3
_BACKOFF_SECONDS = 1.5

# Errors that mean *our* code is wrong, not that Groq failed. Re-raised
# untouched, and never retried, so a bug cannot be reported to the user as a
# transient infrastructure outage.
_PROGRAMMING_ERRORS = (NameError, AttributeError)


@runtime_checkable
class LLM(Protocol):
    """Anything that turns a system and user prompt into text."""

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Return the model's reply as plain text."""
        ...


class GroqLLM:
    """Groq chat completions with bounded retry on transient failures."""

    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None) -> None:
        settings = get_settings()
        self._model = model or settings.groq_model
        self._api_key = api_key or settings.groq_api_key
        self._timeout = settings.groq_timeout_seconds
        self._client = None

    def _get_client(self) -> "Groq":
        """Create the Groq client once."""
        if self._client is None:
            try:
                from groq import Groq

                self._client = Groq(api_key=self._api_key, timeout=self._timeout)
            except _PROGRAMMING_ERRORS:
                raise
            except Exception as exc:
                raise LLMError("The Groq client could not be created.") from exc
        return self._client

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Call Groq, retrying transient failures, then raise LLMError if it will not settle."""
        client = self._get_client()
        last_error: Optional[Exception] = None

        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                started = time.perf_counter()
                response = client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                content = (response.choices[0].message.content or "").strip()
                if not content:
                    raise LLMError("The language model returned an empty response.")
                logger.info("groq completion ok model=%s in %dms", self._model, elapsed_ms)
                return content

            except LLMError:
                raise
            except _PROGRAMMING_ERRORS:
                raise
            except Exception as exc:
                last_error = exc
                logger.warning("groq attempt %d/%d failed: %s",
                               attempt, _MAX_ATTEMPTS, type(exc).__name__)
                if attempt < _MAX_ATTEMPTS:
                    time.sleep(_BACKOFF_SECONDS * attempt)

        raise LLMError(
            "The language model is unavailable right now. Please try again shortly.",
            details={"model": self._model},
        ) from last_error


class FakeLLM:
    """Scripted LLM for tests. Records the last prompts it received."""

    def __init__(self, response: str = "Grounded answer [1].", raise_error: bool = False) -> None:
        self._response = response
        self._raise_error = raise_error
        self.last_system: Optional[str] = None
        self.last_user: Optional[str] = None
        self.call_count = 0

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Return the scripted response, or raise if configured to fail."""
        self.call_count += 1
        self.last_system = system
        self.last_user = user
        if self._raise_error:
            raise LLMError("Simulated Groq outage.")
        return self._response


@lru_cache
def get_llm() -> LLM:
    """Return the process-wide LLM client."""
    return GroqLLM()
