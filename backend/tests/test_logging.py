"""The redaction filter must mask credentials before they reach a handler."""
import logging

from app.core.logging import RedactionFilter


def _render(record: logging.LogRecord) -> str:
    RedactionFilter().filter(record)
    return logging.Formatter("%(message)s").format(record)


def _record(message: str, *args: object) -> logging.LogRecord:
    return logging.LogRecord(
        name="test", level=logging.INFO, pathname=__file__, lineno=1,
        msg=message, args=args, exc_info=None,
    )


def test_dsn_password_is_masked() -> None:
    rendered = _render(_record("connecting to mysql+pymysql://rag_app:sup3rs3cret@localhost:3306/db"))
    assert "sup3rs3cret" not in rendered
    assert "rag_app" in rendered


def test_groq_key_keeps_only_a_short_prefix() -> None:
    rendered = _render(_record("using key gsk_ABCD1234567890abcdefghij"))
    assert "1234567890abcdefghij" not in rendered
    assert "gsk_ABCD***" in rendered


def test_keyword_password_is_masked() -> None:
    assert "hunter2" not in _render(_record("login failed password=hunter2"))


def test_percent_style_arguments_are_rendered_before_masking() -> None:
    rendered = _render(_record("user %s connected to %s", "alice", "db"))
    assert rendered == "user alice connected to db"


def test_literal_percent_in_message_survives_formatting() -> None:
    assert "100%" in _render(_record("progress 100% complete"))


def test_traceback_is_redacted() -> None:
    try:
        raise RuntimeError("cannot reach mysql+pymysql://rag_app:sup3rs3cret@localhost/db")
    except RuntimeError:
        import sys
        record = logging.LogRecord(
            name="test", level=logging.ERROR, pathname=__file__, lineno=1,
            msg="connection failed", args=(), exc_info=sys.exc_info(),
        )

    RedactionFilter().filter(record)
    assert record.exc_text is not None
    assert "sup3rs3cret" not in record.exc_text
