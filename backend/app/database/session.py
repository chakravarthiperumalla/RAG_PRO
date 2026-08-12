"""Engine, session factory, and the FastAPI session dependency."""
import logging
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()

engine = create_engine(
    _settings.database_url,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def get_db() -> Iterator[Session]:
    """Yield a session and guarantee it is closed, rolling back on error."""
    session = SessionLocal()
    try:
        yield session
    except SQLAlchemyError:
        session.rollback()
        logger.exception("database session rolled back")
        raise
    finally:
        session.close()
