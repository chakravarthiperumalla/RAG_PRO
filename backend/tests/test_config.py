"""Settings must come from the environment, with no secret defaults."""
import pytest
from sqlalchemy.engine.url import make_url

from app.core.config import Settings, get_settings


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "localhost")
    monkeypatch.setenv("MYSQL_PORT", "3306")
    monkeypatch.setenv("MYSQL_DATABASE", "resume_rag")
    monkeypatch.setenv("MYSQL_USER", "rag_app")
    monkeypatch.setenv("MYSQL_PASSWORD", "secret")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    settings = Settings()

    assert settings.database_url == (
        "mysql+pymysql://rag_app:secret@localhost:3306/resume_rag?charset=utf8mb4"
    )
    assert settings.test_database_url.endswith("resume_rag_test?charset=utf8mb4")


def test_defaults_match_the_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("MYSQL_PASSWORD", "secret")

    settings = Settings()

    assert settings.chunk_size == 800
    assert settings.chunk_overlap == 150
    assert settings.retrieval_top_k == 6


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("MYSQL_PASSWORD", "secret")
    get_settings.cache_clear()

    try:
        assert get_settings() is get_settings()
    finally:
        # Without this, the lru_cache keeps the Settings built from this
        # test's fake MYSQL_PASSWORD alive for the rest of the session:
        # monkeypatch reverts the env var on teardown, but not the cached
        # singleton, so any later test calling get_settings() fresh (e.g.
        # test_models.py's fixture) would try to authenticate with "secret"
        # instead of the real credential.
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "password",
    ["p@ss:w/rd#1", "has space", "a+b", "plain", "%40already", "sp ace@and:colon"],
)
def test_password_round_trips_through_the_sqlalchemy_url_parser(
    password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whatever we encode must decode back to the exact original password."""
    monkeypatch.setenv("MYSQL_PASSWORD", password)
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    url = make_url(Settings().database_url)

    assert url.password == password
    assert url.username == "rag_app"
    assert url.host == "localhost"
    assert url.database == "resume_rag"
