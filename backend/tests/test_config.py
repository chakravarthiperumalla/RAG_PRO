"""Settings must come from the environment, with no secret defaults."""
import pytest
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

    assert get_settings() is get_settings()


def test_special_characters_in_password_are_encoded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYSQL_PASSWORD", "p@ss:w/rd#1")
    monkeypatch.setenv("JWT_SECRET", "test-secret")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    url = Settings().database_url

    assert "p%40ss%3Aw%2Frd%231" in url
    assert "p@ss:w/rd#1" not in url
    assert url.count("@") == 1
