"""Hashing must be salted and one-way; tokens must expire and be verified."""
from datetime import timedelta

import pytest

from app.core.exceptions import AuthError
from app.core.security import (
    create_access_token, decode_access_token, hash_password, verify_password,
)


def test_hash_is_not_the_plaintext() -> None:
    hashed = hash_password("correct horse battery staple")
    assert hashed != "correct horse battery staple"
    assert hashed.startswith("$2b$")


def test_same_password_hashes_differently_each_time() -> None:
    assert hash_password("same") != hash_password("same")


def test_verify_accepts_correct_and_rejects_wrong() -> None:
    hashed = hash_password("s3cret")
    assert verify_password("s3cret", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_round_trip_token_returns_user_id() -> None:
    assert decode_access_token(create_access_token(42)) == 42


def test_expired_token_is_rejected() -> None:
    token = create_access_token(42, expires_minutes=-1)
    with pytest.raises(AuthError, match="expired"):
        decode_access_token(token)


def test_tampered_token_is_rejected() -> None:
    token = create_access_token(42)
    with pytest.raises(AuthError):
        decode_access_token(token + "x")


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(AuthError):
        decode_access_token("not-a-jwt")
