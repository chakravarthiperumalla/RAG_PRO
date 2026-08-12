"""Logging setup with a filter that keeps secrets out of the log stream."""
import logging
import re
import sys
import traceback

# (pattern, replacement) pairs applied to every log line.
_REDACTIONS: list[tuple[re.Pattern[str], str]] = [
    # Groq keys: keep a 4-character prefix so a key can be told apart in logs.
    (re.compile(r"(gsk_[A-Za-z0-9]{4})[A-Za-z0-9]+"), r"\1***"),
    # keyword=value / keyword: value idioms.
    (re.compile(r"(?i)\b(password|api[_-]?key|token|secret)\s*[=:]\s*\S+"), r"\1=***"),
    # DSN credentials: scheme://user:PASSWORD@host. The MySQL URL this app
    # builds carries no "password" keyword, so the keyword rule above misses
    # it entirely — this is the pattern that actually protects it.
    (re.compile(r"(://[^:/@\s]+:)[^@\s]+(@)"), r"\1***\2"),
]


def _redact(text: str) -> str:
    """Mask every credential-shaped substring in a rendered log line."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactionFilter(logging.Filter):
    """Mask credential-shaped substrings in every emitted record.

    Tracebacks are redacted too. A driver-level connection error routinely
    embeds the full DSN, so redacting only the message would leak the
    password through any logger.exception() call.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(record.getMessage())
        record.args = ()

        if record.exc_info and not record.exc_text:
            # Pre-rendering into exc_text stops Formatter re-deriving an
            # unredacted traceback from exc_info later.
            record.exc_text = _redact("".join(traceback.format_exception(*record.exc_info)))

        return True


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging once, with redaction attached."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-8s %(name)s | %(message)s")
    )
    handler.addFilter(RedactionFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    logging.getLogger("httpx").setLevel(logging.WARNING)
