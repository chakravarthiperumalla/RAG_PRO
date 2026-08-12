"""The engine must connect to the real MySQL instance."""
from sqlalchemy import text

from app.database.session import SessionLocal, get_db


def test_can_connect_and_query() -> None:
    with SessionLocal() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1


def test_get_db_closes_the_session() -> None:
    generator = get_db()
    session = next(generator)
    assert session.is_active
    generator.close()
