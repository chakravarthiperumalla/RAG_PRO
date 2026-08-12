"""Models must persist and cascade correctly against the test database."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base
from app.models import Document, DocumentChunk, DocumentType, ProcessingStatus, User


@pytest.fixture()
def session() -> Session:
    engine = create_engine(get_settings().test_database_url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as db:
        yield db
    engine.dispose()


def test_user_email_is_unique(session: Session) -> None:
    session.add(User(email="a@b.com", hashed_password="x", full_name="A"))
    session.commit()
    session.add(User(email="a@b.com", hashed_password="y", full_name="B"))
    with pytest.raises(Exception):
        session.commit()


def test_deleting_a_document_deletes_its_chunks(session: Session) -> None:
    user = User(email="c@d.com", hashed_password="x", full_name="C")
    session.add(user)
    session.commit()

    document = Document(
        user_id=user.id,
        filename="resume.pdf",
        stored_path="uploads/resume.pdf",
        document_type=DocumentType.RESUME,
        file_type="pdf",
        size_bytes=1024,
    )
    session.add(document)
    session.commit()

    session.add(
        DocumentChunk(
            document_id=document.id,
            user_id=user.id,
            chunk_id=f"{document.id}:0",
            chunk_index=0,
            content="Java, Spring Boot, MySQL",
            section="Skills",
        )
    )
    session.commit()
    assert session.query(DocumentChunk).count() == 1

    session.delete(document)
    session.commit()
    assert session.query(DocumentChunk).count() == 0


def test_new_document_starts_as_pending(session: Session) -> None:
    user = User(email="e@f.com", hashed_password="x", full_name="E")
    session.add(user)
    session.commit()
    document = Document(
        user_id=user.id,
        filename="jd.txt",
        stored_path="uploads/jd.txt",
        document_type=DocumentType.JOB_DESCRIPTION,
        file_type="txt",
        size_bytes=10,
    )
    session.add(document)
    session.commit()
    assert document.processing_status is ProcessingStatus.PENDING
    assert document.chunk_count == 0


def test_enum_columns_store_lowercase_values_in_mysql(session: Session) -> None:
    """The database must spell document_type the same way the API does."""
    from sqlalchemy import text

    row = session.execute(
        text(
            "SELECT COLUMN_TYPE FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'documents' AND COLUMN_NAME = 'document_type'"
        )
    ).scalar_one()

    assert "'resume'" in row
    assert "'job_description'" in row
    assert "'RESUME'" not in row
