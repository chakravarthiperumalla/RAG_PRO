"""Registration and authentication logic. No HTTP concepts appear here."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AuthError, ValidationError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import RegisterRequest, TokenResponse, UserResponse

logger = logging.getLogger(__name__)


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
        endpoint cannot be used to enumerate registered accounts.
        """
        user = self._db.execute(
            select(User).where(User.email == email.lower())
        ).scalar_one_or_none()

        if user is None or not verify_password(password, user.hashed_password):
            raise AuthError("Incorrect email or password.")
        if not user.is_active:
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
