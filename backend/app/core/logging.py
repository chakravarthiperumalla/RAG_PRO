"""Logging setup with a filter that keeps secrets out of the log stream."""
import logging
import re
import sys

_REDACT_PATTERNS = [
    re.compile(r"(gsk_[A-Za-z0-9]{4})[A-Za-z0-9]+"),
    re.compile(r"(?i)(password|api[_-]?key|token|secret)\s*[=:]\s*\S+"),
]


class RedactionFilter(logging.Filter):
    """Mask credential-shaped substrings in every emitted record."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for pattern in _REDACT_PATTERNS:
            message = pattern.sub(lambda m: f"{m.group(1)}***", message)
        record.msg = message
        record.args = ()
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
