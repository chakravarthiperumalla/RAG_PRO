"""Registration and authentication logic. No HTTP concepts appear here."""
import logging
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthError, ValidationError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import RegisterRequest, TokenResponse, UserResponse

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """A throwaway bcrypt hash used to equalise failed-login timing.

    Computed once on first use rather than at import, so the ~250ms bcrypt
    cost is not paid by every process that merely imports this module.
    """
    return hash_password("not-a-real-password-timing-equaliser")


class AuthService:
    """Owns account creation and credential verification."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def register(self, payload: RegisterRequest) -> User:
        """Create a user, rejecting an email that already exists."""
        existing = self._db.execute(
            select(User).where(User.email == payload.email.lower())
        ).scalar_one_or_none()
        if existing is not None:
            raise ValidationError("An account with that email already exists.")

        user = User(
            email=payload.email.lower(),
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name.strip(),
        )
        self._db.add(user)
        self._db.commit()
        self._db.refresh(user)
        logger.info("registered user id=%s", user.id)
        return user

    def authenticate(self, email: str, password: str) -> User:
        """Return the user for valid credentials, else raise AuthError.

        Unknown email and wrong password raise the identical error so the
        endpoint cannot be used to enumerate registered accounts. bcrypt is
        run in both cases — see _dummy_hash — so the response *time* does not
        give away what the response *body* deliberately conceals.
        """
        user = self._db.execute(
            select(User).where(User.email == email.lower())
        ).scalar_one_or_none()

        # Compare against a throwaway hash when the account does not exist.
        # Short-circuiting on `user is None` would skip bcrypt entirely and
        # return in a fraction of the time, which is trivially measurable.
        stored_hash = user.hashed_password if user is not None else _dummy_hash()
        password_matches = verify_password(password, stored_hash)

        if user is None or not password_matches or not user.is_active:
            raise AuthError("Incorrect email or password.")

        logger.info("authenticated user id=%s", user.id)
        return user

    def issue_token(self, user: User) -> TokenResponse:
        """Wrap a signed token and the public user view."""
        settings = get_settings()
        return TokenResponse(
            access_token=create_access_token(user.id),
            expires_in_minutes=settings.jwt_expire_minutes,
            user=UserResponse.model_validate(user),
        )
