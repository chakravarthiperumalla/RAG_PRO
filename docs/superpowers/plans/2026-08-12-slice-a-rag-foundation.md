# Slice A — RAG Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A running application where a user registers, uploads a resume and job description, and asks questions answered strictly from those documents with clickable citations.

**Architecture:** Two separate apps over REST. FastAPI backend layered as thin routes → services → `rag/` package, with MySQL as system of record and ChromaDB holding vectors only. React + Vite + TypeScript frontend on CSS custom-property theme tokens. Retrieval is approach B: hard `user_id` filter, similarity floor, per-document-type quota, MMR diversity, and an explicit no-evidence path that never calls the LLM.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, PyMySQL, ChromaDB, sentence-transformers, langchain-text-splitters, Groq SDK, PyJWT, React 18, Vite, TypeScript, Tailwind CSS, Axios, React Router, Lucide.

## Global Constraints

Every task's requirements implicitly include this section.

- **Python 3.12** only. Not 3.9, not 3.14. Verify with `python --version` inside the venv.
- **Working directory** is `D:\Projects\RAG_PRO`. Shell is PowerShell.
- **MySQL 8.0.33** is already running as service `MySQL80`. Client binary is at
  `C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe` and is **not on PATH**.
- **Never touch the 33 pre-existing databases.** This project owns `resume_rag` and
  `resume_rag_test` and nothing else.
- **No Docker on this machine.** Docker files are written in Slice C but never executed.
- **Secrets only in `.env`**, which is already gitignored. Never commit a real key.
  Never write the MySQL root password into any file.
- **`chunk_size = 800`, `chunk_overlap = 150`** as defaults, both env-configurable.
- **Routes contain no business logic.** Validate, inject user, call one service, return schema.
- **`app/rag/` imports nothing from FastAPI.**
- **Every Chroma query goes through one function** that applies the `user_id` filter.
- The ATS score is always labelled **"Estimated ATS-style compatibility"** (Slice B, stated
  here so the wording is fixed once).
- **Type hints on every function. Docstrings on every service and rag function.**
- Commit after every task.

---

## File Structure

**Backend — `backend/`**

| File | Responsibility |
|---|---|
| `main.py` | App factory, middleware, router mounting, exception handlers |
| `app/core/config.py` | Typed settings from env, single source of configuration |
| `app/core/logging.py` | Log setup with a redaction filter |
| `app/core/exceptions.py` | The exception hierarchy |
| `app/core/security.py` | Password hashing, JWT encode/decode |
| `app/database/session.py` | Engine, `SessionLocal`, `get_db` dependency |
| `app/database/base.py` | Declarative `Base` |
| `app/models/*.py` | One module per aggregate |
| `app/schemas/*.py` | Pydantic contracts, one module per resource |
| `app/services/*.py` | Business logic |
| `app/rag/parsers.py` | PDF/DOCX/TXT/MD → text, plus cleaning |
| `app/rag/chunker.py` | Section detection + splitting |
| `app/rag/embedder.py` | Embedder protocol + HF and fake implementations |
| `app/rag/vector_store.py` | Chroma wrapper, the isolation choke point |
| `app/rag/retriever.py` | Approach B |
| `app/rag/prompts.py` | System and RAG prompt templates |
| `app/rag/llm.py` | LLM protocol + Groq and fake implementations |
| `app/rag/chain.py` | Retrieve → prompt → generate → attach citations |
| `app/api/*.py` | Thin routers |
| `app/deps.py` | Shared FastAPI dependencies |

**Frontend — `frontend/src/`**

| File | Responsibility |
|---|---|
| `styles/tokens.css` | Light + dark custom properties, the whole palette |
| `context/ThemeContext.tsx` | Theme state + persistence |
| `context/AuthContext.tsx` | Token, user, login/logout |
| `services/api.ts` | Axios instance, interceptors |
| `services/*.ts` | One typed client per backend resource |
| `types/api.ts` | TypeScript mirrors of the Pydantic schemas |
| `layouts/AppLayout.tsx` | Sidebar shell |
| `pages/*.tsx` | One per route |
| `components/**` | Reusable UI |

---

## Task 1: Environment, scaffold, and typed configuration

**Files:**
- Create: `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/core/logging.py`, `backend/tests/conftest.py`, `backend/tests/test_config.py`, `.env.example`, `backend/app/__init__.py` (and `__init__.py` in every `app/` subpackage)

**Interfaces:**
- Consumes: nothing
- Produces: `get_settings() -> Settings` (cached singleton). `Settings` exposes
  `database_url: str`, `test_database_url: str`, `jwt_secret: str`, `jwt_algorithm: str`,
  `jwt_expire_minutes: int`, `groq_api_key: str`, `groq_model: str`,
  `embedding_model: str`, `chroma_persist_directory: str`, `chroma_collection: str`,
  `upload_directory: str`, `max_upload_mb: int`, `chunk_size: int`, `chunk_overlap: int`,
  `retrieval_top_k: int`, `similarity_threshold: float`, `mmr_lambda: float`,
  `cors_origins: list[str]`. Also `setup_logging() -> None`.

- [ ] **Step 1: Verify Python 3.12 and create the venv**

```powershell
Set-Location D:\Projects\RAG_PRO
py -3.12 --version          # must print Python 3.12.x
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe --version
```

Expected: `Python 3.12.10` from both commands.

- [ ] **Step 2: Write `backend/requirements.txt`**

```text
fastapi==0.115.6
uvicorn[standard]==0.34.0
pydantic==2.10.4
pydantic-settings==2.7.0
sqlalchemy==2.0.36
pymysql==1.1.1
cryptography==44.0.0
python-multipart==0.0.20
pyjwt==2.10.1
passlib==1.7.4
bcrypt==4.0.1
pypdf==5.1.0
python-docx==1.1.2
chromadb==1.5.9
sentence-transformers==3.3.1
langchain-text-splitters==0.3.4
groq==0.15.0
pyyaml==6.0.2
httpx==0.28.1
pytest==8.3.4
pytest-asyncio==0.25.0
```

`bcrypt` is pinned to 4.0.1 deliberately: passlib 1.7.4 reads `bcrypt.__about__.__version__`, which bcrypt 4.1+ removed, producing a noisy startup error. `cryptography` is required by PyMySQL for MySQL 8's `caching_sha2_password` auth.

- [ ] **Step 3: Install dependencies**

```powershell
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Expected: completes without error. This downloads torch (~2.5GB) as a sentence-transformers dependency and will take several minutes.

- [ ] **Step 4: Create package directories**

```powershell
$dirs = @('app','app/api','app/core','app/models','app/schemas','app/services','app/rag','app/database','app/utils','tests')
foreach ($d in $dirs) {
  New-Item -ItemType Directory -Force "backend\$d" | Out-Null
  New-Item -ItemType File -Force "backend\$d\__init__.py" | Out-Null
}
New-Item -ItemType Directory -Force 'chroma_data','uploads','samples' | Out-Null
```

Note: `New-Item -ItemType File -Force` truncates an existing file. These files are new and empty, so it is safe here only.

- [ ] **Step 5: Write the failing test — `backend/tests/test_config.py`**

```python
"""Settings must come from the environment, with no secret defaults."""
import os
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
```

- [ ] **Step 6: Run the test and confirm it fails**

```powershell
Set-Location D:\Projects\RAG_PRO\backend
.venv\Scripts\python.exe -m pytest tests/test_config.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.config'`.

- [ ] **Step 7: Write `backend/app/core/config.py`**

```python
"""Typed application configuration, sourced entirely from the environment."""
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# app/core/config.py -> app/core -> app -> backend -> repository root
_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """All runtime configuration. No secret has a usable default."""

    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_database: str = "resume_rag"
    mysql_test_database: str = "resume_rag_test"
    mysql_user: str = "rag_app"
    mysql_password: str = ""

    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    groq_timeout_seconds: int = 60

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_persist_directory: str = "../chroma_data"
    chroma_collection: str = "document_chunks"

    upload_directory: str = "../uploads"
    max_upload_mb: int = 10

    chunk_size: int = 800
    chunk_overlap: int = 150

    retrieval_top_k: int = 6
    # Tuned for all-MiniLM-L6-v2, whose cosine similarities for genuinely
    # related resume/JD passages commonly land in the 0.2-0.4 band. A 0.25
    # floor was observed rejecting real matches — a question about missing
    # requirements retrieved a single chunk at 0.27 and dropped the rest.
    similarity_threshold: float = 0.15
    mmr_lambda: float = 0.6
    per_type_quota: int = 3

    # NoDecode is required: pydantic-settings JSON-decodes complex types from
    # the environment BEFORE any mode="before" validator runs, so a plain
    # "a,b" value would raise a JSON parse error and never reach _split_origins.
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be given as a comma-separated string."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    def _url_for(self, database: str) -> str:
        """Build a SQLAlchemy DSN, percent-encoding the credentials.

        A password containing @ : / % or # would otherwise corrupt the
        user/host boundary of the URL and break the connection.

        `quote`, not `quote_plus`: quote_plus encodes a space as "+", but
        SQLAlchemy's URL parser decodes with unquote, which leaves "+"
        untouched. A password containing a space would silently arrive at
        MySQL corrupted. Verified against sqlalchemy 2.0.36.
        """
        user = quote(self.mysql_user, safe="")
        password = quote(self.mysql_password, safe="")
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{database}?charset=utf8mb4"
        )

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL for the application database."""
        return self._url_for(self.mysql_database)

    @property
    def test_database_url(self) -> str:
        """SQLAlchemy URL for the isolated test database."""
        return self._url_for(self.mysql_test_database)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()
```

- [ ] **Step 8: Write `backend/app/core/logging.py`**

```python
"""Logging setup with a filter that keeps secrets out of the log stream."""
import logging
import re
import sys
import traceback

# (pattern, replacement) pairs applied to every log line.
_REDACTIONS: list[tuple[re.Pattern[str], str]] = [
    # Groq keys: keep a 4-character prefix so a key can be told apart in logs.
    (re.compile(r"(gsk_[A-Za-z0-9]{4})[A-Za-z0-9]+"), r"\1***"),
    # keyword=value / keyword: value idioms.
    (re.compile(r"(?i)\b(password|api[_-]?key|token|secret)\s*[=:]\s*\S+"), r"\1=***"),
    # DSN credentials: scheme://user:PASSWORD@host. The MySQL URL this app
    # builds carries no "password" keyword, so the keyword rule above misses
    # it entirely — this is the pattern that actually protects it.
    (re.compile(r"(://[^:/@\s]+:)[^@\s]+(@)"), r"\1***\2"),
]


def _redact(text: str) -> str:
    """Mask every credential-shaped substring in a rendered log line."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactionFilter(logging.Filter):
    """Mask credential-shaped substrings in every emitted record.

    Tracebacks are redacted too. A driver-level connection error routinely
    embeds the full DSN, so redacting only the message would leak the
    password through any logger.exception() call.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(record.getMessage())
        record.args = ()

        if record.exc_info and not record.exc_text:
            # Pre-rendering into exc_text stops Formatter re-deriving an
            # unredacted traceback from exc_info later.
            record.exc_text = _redact("".join(traceback.format_exception(*record.exc_info)))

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
```

- [ ] **Step 9: Write `backend/tests/conftest.py`**

```python
"""Shared pytest configuration. Guarantees `app` is importable."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# backend/tests/conftest.py -> backend/tests -> backend -> repository root
_REPO_ROOT = Path(__file__).resolve().parents[2]

# These placeholders apply only when no .env exists yet, so Settings() does
# not raise during test collection on a fresh clone. Setting them
# unconditionally would break the real-database tests: pydantic-settings ranks
# real environment variables ABOVE .env values, so a placeholder would silently
# replace the real MySQL password.
if not (_REPO_ROOT / ".env").exists():
    os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
    os.environ.setdefault("GROQ_API_KEY", "test-key")
    os.environ.setdefault("MYSQL_PASSWORD", "test-password")
```

- [ ] **Step 10: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_config.py -v
```

Expected: 3 passed.

- [ ] **Step 11: Write `.env.example` at the repository root**

```text
# Copy to .env and fill in. .env is gitignored — never commit it.

MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=resume_rag
MYSQL_TEST_DATABASE=resume_rag_test
MYSQL_USER=rag_app
MYSQL_PASSWORD=

JWT_SECRET=
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

GROQ_API_KEY=
GROQ_MODEL=llama-3.3-70b-versatile

EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
CHROMA_PERSIST_DIRECTORY=../chroma_data
CHROMA_COLLECTION=document_chunks

UPLOAD_DIRECTORY=../uploads
MAX_UPLOAD_MB=10

CHUNK_SIZE=800
CHUNK_OVERLAP=150

RETRIEVAL_TOP_K=6
SIMILARITY_THRESHOLD=0.25
MMR_LAMBDA=0.6
PER_TYPE_QUOTA=3

CORS_ORIGINS=http://localhost:5173
LOG_LEVEL=INFO
```

- [ ] **Step 12: Commit**

```powershell
git add backend .env.example
git commit -m "feat(config): typed settings, redacting logger, backend scaffold"
```

---

## Task 2: Database, schema, and the dedicated MySQL user

**Files:**
- Create: `backend/app/database/base.py`, `backend/app/database/session.py`, `backend/scripts/create_database.sql`, `backend/tests/test_database.py`

**Interfaces:**
- Consumes: `get_settings()` from Task 1
- Produces: `Base` (declarative base), `engine`, `SessionLocal`, `get_db() -> Iterator[Session]`

- [ ] **Step 1: Write `backend/scripts/create_database.sql`**

Replace `CHANGE_ME_STRONG_PASSWORD` with a generated password before running. That same password goes into `.env` as `MYSQL_PASSWORD`, and nowhere else.

```sql
CREATE DATABASE IF NOT EXISTS resume_rag
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS resume_rag_test
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'rag_app'@'localhost'
  IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON resume_rag.*      TO 'rag_app'@'localhost';
GRANT ALL PRIVILEGES ON resume_rag_test.* TO 'rag_app'@'localhost';
FLUSH PRIVILEGES;
```

The grants are scoped to exactly two schemas, so this user cannot read the 33 unrelated databases on the instance.

- [ ] **Step 2: Run it as root, then discard the root password**

```powershell
& 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe' -u root -p `
  -e "source D:/Projects/RAG_PRO/backend/scripts/create_database.sql"
```

Enter the root password at the prompt. Using `-p` with no inline value keeps it out of shell history.

Verify, entering the new app password when prompted:

```powershell
& 'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe' -u rag_app -p -e "SHOW DATABASES;"
```

Expected: exactly `information_schema`, `resume_rag`, `resume_rag_test`, and `performance_schema`. Seeing the other 33 databases means the grants are too broad — fix before continuing.

- [ ] **Step 3: Write `backend/app/database/base.py`**

```python
"""Declarative base shared by every ORM model."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
```

- [ ] **Step 4: Write the failing test — `backend/tests/test_database.py`**

```python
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
```

- [ ] **Step 5: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_database.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.database.session'`.

- [ ] **Step 6: Write `backend/app/database/session.py`**

```python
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
```

`pool_pre_ping` matters here: MySQL closes idle connections after `wait_timeout`, and without it the first request after an idle period fails with "server has gone away".

- [ ] **Step 7: Create `.env` from the template**

```powershell
Copy-Item .env.example .env
```

Then fill in `MYSQL_PASSWORD` (the app password from Step 1), `JWT_SECRET`, and `GROQ_API_KEY`. Generate the JWT secret with:

```powershell
backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

- [ ] **Step 8: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_database.py -v
```

Expected: 2 passed.

- [ ] **Step 9: Commit**

```powershell
git add backend
git commit -m "feat(db): engine, session dependency, scoped MySQL app user"
```

---

## Task 3: ORM models

**Files:**
- Create: `backend/app/models/user.py`, `backend/app/models/document.py`, `backend/app/models/chat.py`, `backend/app/models/job.py`, `backend/app/models/analysis.py`, `backend/app/models/__init__.py`, `backend/scripts/init_db.py`, `backend/tests/test_models.py`

**Interfaces:**
- Consumes: `Base` from Task 2
- Produces: `User`, `Document`, `DocumentChunk`, `ChatSession`, `ChatMessage`,
  `JobApplication`, `JobMatch`, `Skill`, `DocumentSkill`, `AnalysisResult`, and the enums
  `DocumentType`, `ProcessingStatus`. All ten are re-exported from `app.models`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_models.py`**

```python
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
```

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_models.py -v
```

Expected: FAIL — `ImportError: cannot import name 'Document' from 'app.models'`.

- [ ] **Step 3: Write `backend/app/models/user.py`**

```python
"""User account model."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.document import Document


class User(Base):
    """A registered job seeker. Owns every other row in the system."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    documents: Mapped[list["Document"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
```

- [ ] **Step 4: Write `backend/app/models/document.py`**

```python
"""Document and chunk models."""
from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.user import User


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """Store enum *values* in MySQL, not member names.

    SQLAlchemy defaults to persisting `DocumentType.RESUME` as "RESUME".
    The REST API, the ChromaDB metadata, and the frontend types all use
    "resume", so without this the database is the only place spelling it
    differently — which breaks raw SQL and confuses anyone reading the schema.
    """
    return [member.value for member in enum_cls]


class DocumentType(str, enum.Enum):
    """The five document categories the assistant reasons over."""

    RESUME = "resume"
    JOB_DESCRIPTION = "job_description"
    COMPANY_INFO = "company_info"
    INTERVIEW_PREP = "interview_prep"
    OTHER = "other"


class ProcessingStatus(str, enum.Enum):
    """Lifecycle of the parse → chunk → embed pipeline."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class Document(Base):
    """An uploaded file plus the state of its ingestion."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(512), nullable=False)
    document_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, values_callable=_enum_values), nullable=False, index=True
    )
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    processing_status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus, values_callable=_enum_values),
        default=ProcessingStatus.PENDING,
        nullable=False,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    upload_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="documents")
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (Index("ix_documents_user_type", "user_id", "document_type"),)


class DocumentChunk(Base):
    """One retrievable passage. Text lives here so citations never hit Chroma."""

    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chunk_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    section: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    document: Mapped["Document"] = relationship(back_populates="chunks")
```

- [ ] **Step 5: Write `backend/app/models/chat.py`**

```python
"""Chat session and message models."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class ChatSession(Base):
    """A named conversation belonging to one user."""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("job_applications.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), default="New conversation", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChatMessage.id",
    )


class ChatMessage(Base):
    """One turn. Assistant turns carry their citation payload in `sources`."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped["ChatSession"] = relationship(back_populates="messages")
```

- [ ] **Step 6: Write `backend/app/models/job.py`**

```python
"""Job application, match, and skill models. Populated in Slice B."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class JobApplication(Base):
    """A company + role the user is targeting, with its attached documents."""

    __tablename__ = "job_applications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    resume_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    job_description_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    company_info_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    matches: Mapped[list["JobMatch"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", passive_deletes=True
    )


class JobMatch(Base):
    """A computed match result. Scores are deterministic; prose comes from the LLM."""

    __tablename__ = "job_matches"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_application_id: Mapped[int] = mapped_column(
        ForeignKey("job_applications.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)
    skills_score: Mapped[float] = mapped_column(Float, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False)
    education_score: Mapped[float] = mapped_column(Float, nullable=False)
    project_score: Mapped[float] = mapped_column(Float, nullable=False)
    certification_score: Mapped[float] = mapped_column(Float, nullable=False)
    matched_skills: Mapped[list] = mapped_column(JSON, nullable=False)
    missing_skills: Mapped[list] = mapped_column(JSON, nullable=False)
    partial_skills: Mapped[list] = mapped_column(JSON, nullable=False)
    concerns: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    recommendations: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    application: Mapped["JobApplication"] = relationship(back_populates="matches")


class Skill(Base):
    """Canonical skill from the taxonomy. `name` is the normalised form."""

    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)


class DocumentSkill(Base):
    """A skill observed in a document, with the chunk that evidences it."""

    __tablename__ = "document_skills"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), index=True, nullable=False
    )
    evidence_chunk_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    __table_args__ = (
        Index("ux_document_skill", "document_id", "skill_id", unique=True),
    )
```

- [ ] **Step 7: Write `backend/app/models/analysis.py`**

```python
"""Generic store for ATS, interview, and resume-improvement results."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnalysisResult(Base):
    """One analysis run. `analysis_type` is ats | interview | resume_improve."""

    __tablename__ = "analysis_results"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=True, index=True
    )
    analysis_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
```

- [ ] **Step 8: Write `backend/app/models/__init__.py`**

```python
"""Re-export every model so `Base.metadata` is complete on a single import."""
from app.models.analysis import AnalysisResult
from app.models.chat import ChatMessage, ChatSession
from app.models.document import Document, DocumentChunk, DocumentType, ProcessingStatus
from app.models.job import DocumentSkill, JobApplication, JobMatch, Skill
from app.models.user import User

__all__ = [
    "AnalysisResult",
    "ChatMessage",
    "ChatSession",
    "Document",
    "DocumentChunk",
    "DocumentSkill",
    "DocumentType",
    "JobApplication",
    "JobMatch",
    "ProcessingStatus",
    "Skill",
    "User",
]
```

Importing every model here is not stylistic. SQLAlchemy resolves `relationship()` strings against classes registered on `Base`, so a model that is never imported produces a `NoForeignKeysError` at first use.

- [ ] **Step 9: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_models.py -v
```

Expected: 3 passed.

- [ ] **Step 10: Write `backend/scripts/init_db.py`**

```python
"""Create every table in the application database. Idempotent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database.base import Base  # noqa: E402
from app.database.session import engine  # noqa: E402
import app.models  # noqa: E402,F401  (registers all mappers)


def main() -> None:
    """Issue CREATE TABLE for anything missing."""
    Base.metadata.create_all(engine)
    print("Created tables:", ", ".join(sorted(Base.metadata.tables)))


if __name__ == "__main__":
    main()
```

- [ ] **Step 11: Run it**

```powershell
.venv\Scripts\python.exe scripts\init_db.py
```

Expected: prints all ten table names.

- [ ] **Step 12: Commit**

```powershell
git add backend
git commit -m "feat(models): ten-table schema with cascades and init script"
```

---

## Task 4: Exception hierarchy, error envelope, and the app factory

**Files:**
- Create: `backend/app/core/exceptions.py`, `backend/main.py`, `backend/tests/test_errors.py`

**Interfaces:**
- Consumes: `get_settings()`, `setup_logging()` from Task 1
- Produces: `AppError` and subclasses `ValidationError`, `AuthError`, `NotFoundError`,
  `DocumentParseError`, `EmbeddingError`, `VectorStoreError`, `LLMError`,
  `NoRelevantContextError`; each with `.status_code: int`, `.code: str`, `.message: str`,
  `.details: dict`. Also `create_app() -> FastAPI` and module-level `app`.

- [ ] **Step 1: Write the failing test — `backend/tests/test_errors.py`**

```python
"""Every failure must reach the client as the same JSON envelope."""
from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.core.exceptions import DocumentParseError, LLMError, NotFoundError
from main import create_app

app = create_app()
probe = APIRouter()


@probe.get("/_probe/notfound")
async def _notfound() -> None:
    raise NotFoundError("Document 42 not found")


@probe.get("/_probe/parse")
async def _parse() -> None:
    raise DocumentParseError("Corrupt PDF", details={"filename": "broken.pdf"})


@probe.get("/_probe/llm")
async def _llm() -> None:
    raise LLMError("Groq unreachable")


@probe.get("/_probe/boom")
async def _boom() -> None:
    raise RuntimeError("unexpected internal failure with secret=hunter2")


app.include_router(probe)
client = TestClient(app, raise_server_exceptions=False)


def test_health_is_open() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_not_found_envelope() -> None:
    response = client.get("/_probe/notfound")
    assert response.status_code == 404
    body = response.json()["error"]
    assert body["code"] == "not_found"
    assert body["message"] == "Document 42 not found"


def test_parse_error_carries_details() -> None:
    response = client.get("/_probe/parse")
    assert response.status_code == 422
    assert response.json()["error"]["details"]["filename"] == "broken.pdf"


def test_llm_failure_is_503_not_a_fabricated_answer() -> None:
    response = client.get("/_probe/llm")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_error"


def test_unexpected_errors_do_not_leak_internals() -> None:
    response = client.get("/_probe/boom")
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert "hunter2" not in response.text
```

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_errors.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.exceptions'`.

- [ ] **Step 3: Write `backend/app/core/exceptions.py`**

```python
"""One exception hierarchy, mapped to one client-facing JSON envelope."""
from typing import Any, Optional


class AppError(Exception):
    """Base for every deliberate application failure."""

    status_code: int = 500
    code: str = "app_error"

    def __init__(self, message: str, details: Optional[dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Render the envelope body."""
        return {"code": self.code, "message": self.message, "details": self.details}


class ValidationError(AppError):
    """Client sent something structurally acceptable but semantically wrong."""

    status_code = 400
    code = "validation_error"


class AuthError(AppError):
    """Missing, invalid, or expired credentials."""

    status_code = 401
    code = "auth_error"


class NotFoundError(AppError):
    """Requested resource does not exist for this user."""

    status_code = 404
    code = "not_found"


class DocumentParseError(AppError):
    """File could not be read: unsupported, empty, or corrupt."""

    status_code = 422
    code = "document_parse_error"


class EmbeddingError(AppError):
    """The embedding model failed to load or encode."""

    status_code = 503
    code = "embedding_error"


class VectorStoreError(AppError):
    """ChromaDB was unreachable or rejected the operation."""

    status_code = 503
    code = "vector_store_error"


class LLMError(AppError):
    """Groq failed. Never degrade this into an invented answer."""

    status_code = 503
    code = "llm_error"


class NoRelevantContextError(AppError):
    """Retrieval found nothing above the similarity floor."""

    status_code = 200
    code = "no_relevant_context"
```

`NoRelevantContextError` carries status 200 on purpose. "I could not find evidence in your documents" is a correct, successful answer, not an HTTP failure — it is raised so the chain has one exit path, and the chat service converts it into a normal response body.

- [ ] **Step 4: Write `backend/main.py`**

```python
"""Application factory: middleware, exception handlers, router mounting."""
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    setup_logging(settings.log_level)

    application = FastAPI(
        title="Resume & Job Description RAG Assistant",
        version="0.1.0",
        description="Answers questions about job fit, grounded strictly in uploaded documents.",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Attach a request id and log method, path, status, and duration."""
        request_id = uuid.uuid4().hex[:8]
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "%s %s %s -> %s (%dms)",
            request_id, request.method, request.url.path, response.status_code, elapsed_ms,
        )
        response.headers["X-Request-ID"] = request_id
        return response

    @application.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        logger.warning("%s: %s", exc.code, exc.message)
        return JSONResponse(status_code=exc.status_code, content={"error": exc.to_dict()})

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        """Map FastAPI/Starlette HTTPExceptions into the same envelope.

        Without this, anything raising HTTPException — including FastAPI's own
        404 and 405 responses — returns {"detail": ...} instead of the
        {"error": {...}} shape every other failure uses, so a client would need
        two parsers for one API.
        """
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"http_{exc.status_code}",
                    "message": str(exc.detail),
                    "details": {},
                }
            },
            headers=getattr(exc, "headers", None),
        )

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Return validation failures without echoing the submitted values.

        Pydantic puts the rejected value in each error's "input" key. On the
        register and login routes that value is the user's plaintext password,
        so a 422 would hand it straight back in the response body — and into
        any client-side error log. "input" and "ctx" are stripped for that
        reason; the field location and message are enough to fix a request.
        """
        safe_errors = [
            {key: value for key, value in error.items() if key not in {"input", "ctx"}}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "request_validation_error",
                    "message": "Request body or parameters are invalid.",
                    "details": {"errors": safe_errors},
                }
            },
        )

    @application.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error")
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "An unexpected error occurred.",
                    "details": {},
                }
            },
        )

    @application.get("/api/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok", "version": application.version}

    return application


app = create_app()
```

The unexpected-error handler returns a fixed message and never echoes `str(exc)` — that is what keeps `hunter2` out of the response in the test.

- [ ] **Step 5: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_errors.py -v
```

Expected: 5 passed.

- [ ] **Step 6: Start the server and confirm it boots**

```powershell
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000/docs`. Expected: Swagger UI with the health endpoint. Stop with Ctrl+C.

- [ ] **Step 7: Commit**

```powershell
git add backend
git commit -m "feat(core): exception hierarchy, error envelope, app factory"
```

---

## Task 5: Password hashing and JWT

**Files:**
- Create: `backend/app/core/security.py`, `backend/tests/test_security.py`

**Interfaces:**
- Consumes: `get_settings()`, `AuthError`
- Produces: `hash_password(plain: str) -> str`,
  `verify_password(plain: str, hashed: str) -> bool`,
  `create_access_token(subject: int, expires_minutes: int | None = None) -> str`,
  `decode_access_token(token: str) -> int` (returns the user id, raises `AuthError`)

- [ ] **Step 1: Write the failing test — `backend/tests/test_security.py`**

```python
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
```

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_security.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.core.security'`.

- [ ] **Step 3: Write `backend/app/core/security.py`**

```python
"""Password hashing and JWT issue/verify. The only place secrets are used."""
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings
from app.core.exceptions import AuthError

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    """Return a salted bcrypt hash. Never log or return the plaintext."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time comparison of a candidate password against its hash."""
    try:
        return _pwd_context.verify(plain, hashed)
    except ValueError:
        return False


def create_access_token(subject: int, expires_minutes: Optional[int] = None) -> str:
    """Issue a signed JWT whose `sub` claim is the user id."""
    settings = get_settings()
    minutes = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> int:
    """Verify a JWT and return its user id, or raise AuthError."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Token is invalid.") from exc

    subject = payload.get("sub")
    if subject is None:
        raise AuthError("Token is missing its subject claim.")
    try:
        return int(subject)
    except (TypeError, ValueError) as exc:
        raise AuthError("Token subject is malformed.") from exc
```

bcrypt silently truncates input beyond 72 bytes, so the registration schema in Task 6 caps password length at 72 rather than letting a 100-character password be silently equivalent to its first 72 characters.

- [ ] **Step 4: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_security.py -v
```

Expected: 7 passed. If you see `AttributeError: module 'bcrypt' has no attribute '__about__'`, the bcrypt pin from Task 1 did not take — run `pip install bcrypt==4.0.1`.

- [ ] **Step 5: Commit**

```powershell
git add backend
git commit -m "feat(security): bcrypt hashing and JWT issue/verify"
```

---

## Task 6: Authentication — schemas, service, routes, current-user dependency

**Files:**
- Create: `backend/app/schemas/auth.py`, `backend/app/services/auth_service.py`, `backend/app/deps.py`, `backend/app/api/auth.py`, `backend/tests/test_auth_api.py`
- Modify: `backend/main.py` (mount the auth router)
- Modify: `backend/tests/conftest.py` (add the shared test client and DB fixtures)

**Interfaces:**
- Consumes: `User`, `get_db`, security functions, exception classes
- Produces:
  - Schemas `RegisterRequest`, `LoginRequest`, `TokenResponse`, `UserResponse`
  - `AuthService(db: Session)` with `register(payload: RegisterRequest) -> User`,
    `authenticate(email: str, password: str) -> User`, `issue_token(user: User) -> TokenResponse`
  - Dependencies `get_current_user(...) -> User` and `CurrentUser` (an `Annotated` alias)
  - Routes `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`

- [ ] **Step 1: Replace `backend/tests/conftest.py` with the shared fixtures**

```python
"""Shared pytest fixtures: isolated test DB, app client, authenticated client."""
import os
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# See Task 1: placeholders only when no .env exists, never over real values.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if not (_REPO_ROOT / ".env").exists():
    os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
    os.environ.setdefault("GROQ_API_KEY", "test-key")
    os.environ.setdefault("MYSQL_PASSWORD", "test-password")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import get_db  # noqa: E402
import app.models  # noqa: E402,F401
from main import create_app  # noqa: E402

_engine = create_engine(get_settings().test_database_url, pool_pre_ping=True)
_TestSession = sessionmaker(bind=_engine, autocommit=False, autoflush=False)


@pytest.fixture()
def db() -> Iterator[Session]:
    """A clean schema for every test. Drops and recreates all tables."""
    Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)
    session = _TestSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db: Session) -> Iterator[TestClient]:
    """A TestClient whose get_db dependency is bound to the test database.

    Routers are NOT mounted here. `create_app()` already mounts every router,
    so mounting them again would register each route twice and let the fixture
    drift away from how the real application is assembled.
    """
    application = create_app()

    def _override_get_db() -> Iterator[Session]:
        yield db

    application.dependency_overrides[get_db] = _override_get_db
    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()


@pytest.fixture()
def auth_client(client: TestClient) -> TestClient:
    """A TestClient already carrying a registered user's bearer token."""
    response = client.post(
        "/api/auth/register",
        json={"email": "user@example.com", "password": "Str0ngPass!", "full_name": "Test User"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client
```

The `client` fixture mounts routers explicitly rather than relying on `create_app`, so each task can extend it as new routers arrive. When Task 11 and Task 14 add routers, add their `include_router` lines here.

- [ ] **Step 2: Write the failing test — `backend/tests/test_auth_api.py`**

```python
"""Registration, login, identity, and the isolation guarantees around them."""
from fastapi.testclient import TestClient

REGISTER = "/api/auth/register"
LOGIN = "/api/auth/login"
ME = "/api/auth/me"


def _payload(email: str = "a@b.com") -> dict[str, str]:
    return {"email": email, "password": "Str0ngPass!", "full_name": "Alice"}


def test_register_returns_a_token(client: TestClient) -> None:
    response = client.post(REGISTER, json=_payload())
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "a@b.com"


def test_password_never_appears_in_any_response(client: TestClient) -> None:
    response = client.post(REGISTER, json=_payload())
    assert "Str0ngPass!" not in response.text
    assert "password" not in response.json()["user"]


def test_duplicate_email_is_rejected(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(REGISTER, json=_payload())
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_weak_password_is_rejected(client: TestClient) -> None:
    response = client.post(REGISTER, json={"email": "a@b.com", "password": "abc", "full_name": "A"})
    assert response.status_code == 422


def test_malformed_email_is_rejected(client: TestClient) -> None:
    response = client.post(
        REGISTER, json={"email": "not-an-email", "password": "Str0ngPass!", "full_name": "A"}
    )
    assert response.status_code == 422


def test_login_succeeds_with_correct_credentials(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(LOGIN, json={"email": "a@b.com", "password": "Str0ngPass!"})
    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_fails_with_wrong_password(client: TestClient) -> None:
    client.post(REGISTER, json=_payload())
    response = client.post(LOGIN, json={"email": "a@b.com", "password": "WrongPass!"})
    assert response.status_code == 401


def test_login_for_unknown_email_gives_the_same_error(client: TestClient) -> None:
    response = client.post(LOGIN, json={"email": "ghost@b.com", "password": "Str0ngPass!"})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Incorrect email or password."


def test_me_requires_a_token(client: TestClient) -> None:
    assert client.get(ME).status_code == 401


def test_me_rejects_a_garbage_token(client: TestClient) -> None:
    response = client.get(ME, headers={"Authorization": "Bearer nonsense"})
    assert response.status_code == 401


def test_me_returns_the_authenticated_user(auth_client: TestClient) -> None:
    response = auth_client.get(ME)
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"
```

Note the deliberate assertion in `test_login_for_unknown_email_gives_the_same_error`: an unknown email and a wrong password must produce byte-identical responses, otherwise the endpoint becomes an account-enumeration oracle.

- [ ] **Step 3: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_auth_api.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.auth'`.

- [ ] **Step 4: Write `backend/app/schemas/auth.py`**

```python
"""Request and response contracts for authentication."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    """New account details. Password length is capped at bcrypt's 72-byte limit."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    """Credentials for an existing account."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    """Public view of a user. Deliberately has no password field."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class TokenResponse(BaseModel):
    """Issued bearer token plus the authenticated user."""

    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse
```

`EmailStr` requires the `email-validator` package. Add `email-validator==2.2.0` to `requirements.txt` and install it now:

```powershell
.venv\Scripts\python.exe -m pip install email-validator==2.2.0
Add-Content -Path requirements.txt -Value "email-validator==2.2.0"
```

- [ ] **Step 5: Write `backend/app/services/auth_service.py`**

```python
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
```

- [ ] **Step 6: Write `backend/app/deps.py`**

```python
"""Shared FastAPI dependencies."""
from typing import Annotated, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)] = None,
) -> User:
    """Resolve the bearer token to an active user, or raise AuthError."""
    if credentials is None or not credentials.credentials:
        raise AuthError("Authentication credentials were not provided.")

    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthError("Token does not correspond to an active user.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
```

`auto_error=False` is required: with the default, `HTTPBearer` raises its own `HTTPException` and bypasses the `AppError` handler, producing a `{"detail": ...}` body instead of the `{"error": {...}}` envelope every other failure uses.

- [ ] **Step 7: Write `backend/app/api/auth.py`**

```python
"""Authentication routes. Thin: validate, delegate, return."""
from fastapi import APIRouter, status

from app.deps import CurrentUser, DbSession
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    """Create an account and return a token so the client is logged straight in."""
    service = AuthService(db)
    return service.issue_token(service.register(payload))


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Exchange credentials for a bearer token."""
    service = AuthService(db)
    return service.issue_token(service.authenticate(payload.email, payload.password))


@router.get("/me", response_model=UserResponse)
async def me(current_user: CurrentUser) -> UserResponse:
    """Return the authenticated user."""
    return UserResponse.model_validate(current_user)
```

- [ ] **Step 8: Mount the router in `backend/main.py`**

Add the import at the top of the file, after the existing `app.core` imports:

```python
from app.api import auth as auth_routes
```

Then, inside `create_app()`, immediately before `return application`:

```python
    application.include_router(auth_routes.router)
```

- [ ] **Step 9: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_auth_api.py -v
```

Expected: 11 passed.

- [ ] **Step 10: Run the whole suite**

```powershell
.venv\Scripts\python.exe -m pytest -v
```

Expected: everything from Tasks 1-6 passes.

- [ ] **Step 11: Commit**

```powershell
git add backend
git commit -m "feat(auth): register, login, me, and the current-user dependency"
```

---

## Task 7: Document parsers and text cleaning

**Files:**
- Create: `backend/app/rag/parsers.py`, `backend/tests/test_parsers.py`, `samples/sample_resume.txt`, `samples/sample_job_description.txt`, `samples/sample_company_info.md`

**Interfaces:**
- Consumes: `DocumentParseError`
- Produces: `ParsedPage` dataclass with `page: int | None` and `text: str`;
  `parse_document(path: Path, file_type: str) -> list[ParsedPage]`;
  `clean_text(raw: str) -> str`; `SUPPORTED_EXTENSIONS: frozenset[str]`

- [ ] **Step 1: Write the sample documents**

`samples/sample_resume.txt`:

```text
ALEX MORGAN
Backend Engineer | alex.morgan@example.com | Hyderabad, India

SUMMARY
Backend engineer with 4 years building REST services in Java and Python.

SKILLS
Languages: Java, Python, SQL
Frameworks: Spring Boot, FastAPI, Hibernate
Databases: MySQL, PostgreSQL, Redis
Cloud: AWS (EC2, S3, RDS)
Tools: Git, Maven, Postman, JUnit

EXPERIENCE
Software Engineer, Nimbus Systems — 2022 to present
Built and maintained twelve REST endpoints in Spring Boot serving 40k daily requests.
Cut p95 latency from 800ms to 210ms by adding Redis caching and fixing N+1 queries.
Migrated the billing service from a monolith into a separate deployable.

Junior Developer, Corvus Labs — 2021 to 2022
Wrote CRUD APIs in Spring Boot with MySQL and JUnit coverage above 80 percent.

PROJECTS
Travel & Tourism Booking Platform
Spring Boot microservices with MySQL and a React frontend. Implemented JWT auth,
booking flow, and a payment stub. Deployed to AWS EC2.

EDUCATION
B.Tech, Computer Science — JNTU Hyderabad, 2021

CERTIFICATIONS
AWS Certified Cloud Practitioner, 2023
```

`samples/sample_job_description.txt`:

```text
Associate Backend Engineer — Deloitte

ABOUT THE ROLE
We are hiring a backend engineer to build and scale internal microservices.

RESPONSIBILITIES
Design, build, and operate REST APIs used across client-facing products.
Own services end to end, from schema design through production monitoring.
Participate in code review and mentor junior engineers.

REQUIRED SKILLS
Java and Spring Boot, 3+ years
Relational databases, ideally MySQL or PostgreSQL
REST API design and versioning
Docker and Kubernetes
CI/CD pipelines

PREFERRED QUALIFICATIONS
Experience with Kafka or another message broker
Exposure to AWS or Azure
Familiarity with Temporal or another workflow engine

EDUCATION
Bachelor's degree in Computer Science or equivalent experience.
```

`samples/sample_company_info.md`:

```markdown
# Deloitte — Engineering Overview

## Culture
Engineering teams are organised into small pods that own a service end to end.

## Interview Process
1. Recruiter screen, 30 minutes
2. Technical screen, one hour, live coding
3. System design round, one hour
4. Behavioural round with a hiring manager

## Technology
Primarily Java and Spring Boot on Kubernetes, with MySQL and Kafka.
```

Together these give the retriever genuine overlap (Java, Spring Boot, MySQL, REST) and genuine gaps (Kubernetes, Docker, Kafka, Temporal), which is exactly what Slice B's match analysis needs to produce a non-trivial result.

- [ ] **Step 2: Write the failing test — `backend/tests/test_parsers.py`**

```python
"""Parsing must handle all four formats and fail loudly on bad input."""
from pathlib import Path

import pytest

from app.core.exceptions import DocumentParseError
from app.rag.parsers import ParsedPage, clean_text, parse_document

SAMPLES = Path(__file__).resolve().parent.parent.parent / "samples"


def test_parses_txt(tmp_path: Path) -> None:
    path = tmp_path / "a.txt"
    path.write_text("Skills\nJava, Python", encoding="utf-8")
    pages = parse_document(path, "txt")
    assert len(pages) == 1
    assert "Java" in pages[0].text


def test_parses_markdown_and_strips_syntax(tmp_path: Path) -> None:
    path = tmp_path / "a.md"
    path.write_text("# Heading\n\n**Bold** and `code` and [link](http://x.com)", encoding="utf-8")
    text = parse_document(path, "md")[0].text
    assert "Heading" in text
    assert "**" not in text
    assert "http://x.com" not in text
    assert "link" in text


def test_parses_docx(tmp_path: Path) -> None:
    from docx import Document as DocxDocument

    path = tmp_path / "a.docx"
    document = DocxDocument()
    document.add_paragraph("SKILLS")
    document.add_paragraph("Spring Boot, MySQL")
    document.save(path)

    text = parse_document(path, "docx")[0].text
    assert "Spring Boot" in text


def test_parses_pdf_with_page_numbers(tmp_path: Path) -> None:
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    path = tmp_path / "a.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "SKILLS Java Spring Boot")
    pdf.showPage()
    pdf.drawString(72, 720, "EDUCATION B.Tech")
    pdf.showPage()
    pdf.save()

    pages = parse_document(path, "pdf")
    assert len(pages) == 2
    assert pages[0].page == 1
    assert pages[1].page == 2
    assert "Java" in pages[0].text


def test_unsupported_extension_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "a.xyz"
    path.write_text("data", encoding="utf-8")
    with pytest.raises(DocumentParseError, match="Unsupported"):
        parse_document(path, "xyz")


def test_empty_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text("   \n\n  ", encoding="utf-8")
    with pytest.raises(DocumentParseError, match="no readable text"):
        parse_document(path, "txt")


def test_corrupt_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not actually a pdf")
    with pytest.raises(DocumentParseError):
        parse_document(path, "pdf")


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DocumentParseError, match="not found"):
        parse_document(tmp_path / "ghost.txt", "txt")


def test_clean_collapses_whitespace_and_strips_control_chars() -> None:
    assert clean_text("Java   \t Spring\x00Boot") == "Java Spring Boot"


def test_clean_preserves_paragraph_breaks() -> None:
    assert clean_text("SKILLS\n\n\n\nJava") == "SKILLS\n\nJava"


def test_clean_removes_repeated_page_furniture() -> None:
    assert "Page 3 of 9" not in clean_text("Java\nPage 3 of 9\nSpring")


def test_clean_dehyphenates_line_wrapped_words() -> None:
    assert "microservices" in clean_text("micro-\nservices")


def test_sample_resume_parses(tmp_path: Path) -> None:
    pages = parse_document(SAMPLES / "sample_resume.txt", "txt")
    assert "Spring Boot" in pages[0].text
```

- [ ] **Step 3: Install the PDF test dependency**

```powershell
.venv\Scripts\python.exe -m pip install reportlab==4.2.5
Add-Content -Path requirements.txt -Value "reportlab==4.2.5"
```

`reportlab` is used only to synthesise a PDF inside the test, so the suite never depends on a binary fixture committed to the repository.

- [ ] **Step 4: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_parsers.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.parsers'`.

- [ ] **Step 5: Write `backend/app/rag/parsers.py`**

```python
"""Turn PDF, DOCX, TXT, and Markdown files into clean, page-tagged text.

This module knows nothing about HTTP, the database, or FastAPI.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.core.exceptions import DocumentParseError

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = frozenset({"pdf", "docx", "txt", "md", "markdown"})

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PAGE_FURNITURE = re.compile(r"(?im)^\s*page\s+\d+\s*(of\s+\d+)?\s*$")
_HYPHEN_WRAP = re.compile(r"(\w)-\n(\w)")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_HORIZONTAL_SPACE = re.compile(r"[ \t\r\f\v]+")

_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_MD_FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_MD_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)")
_MD_HEADING = re.compile(r"(?m)^#{1,6}\s*")
_MD_BULLET = re.compile(r"(?m)^\s*[-*+]\s+")


@dataclass(frozen=True)
class ParsedPage:
    """One unit of extracted text. `page` is None for formats without pages."""

    page: Optional[int]
    text: str


def clean_text(raw: str) -> str:
    """Normalise extracted text without destroying its section structure.

    Paragraph breaks survive because the chunker uses them to detect sections.
    """
    text = unicodedata.normalize("NFKC", raw)
    # Replaced with a space, not deleted: a stray control character between two
    # words ("Spring\x00Boot") would otherwise fuse them into one token.
    text = _CONTROL_CHARS.sub(" ", text)
    text = _HYPHEN_WRAP.sub(r"\1\2", text)
    text = _PAGE_FURNITURE.sub("", text)
    text = _HORIZONTAL_SPACE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = _MANY_NEWLINES.sub("\n\n", text)
    return text.strip()


def _strip_markdown(raw: str) -> str:
    """Reduce Markdown to prose, keeping link text and code bodies."""
    text = _MD_FENCE.sub(r"\1", raw)
    text = _MD_IMAGE.sub("", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_HEADING.sub("", text)
    text = _MD_BULLET.sub("", text)
    return _MD_EMPHASIS.sub("", text)


def _read_text_file(path: Path) -> str:
    """Read a text file, tolerating a non-UTF-8 encoding."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        logger.warning("falling back to latin-1 for %s", path.name)
        return path.read_text(encoding="latin-1")


def _parse_pdf(path: Path) -> list[ParsedPage]:
    """Extract text from a PDF, one ParsedPage per page that yields content."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    # Deliberately NOT a bare `except Exception`: that would swallow a
    # NameError or AttributeError from our own code and report a genuine bug
    # to the user as "this PDF is corrupt", making it undiagnosable.
    pdf_failures = (PdfReadError, OSError, ValueError, KeyError, TypeError, IndexError)

    try:
        reader = PdfReader(str(path))
    except pdf_failures as exc:
        raise DocumentParseError(
            "The PDF could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    if reader.is_encrypted:
        # decrypt() does NOT raise on a wrong password — it returns
        # PasswordType.NOT_DECRYPTED, which is 0 and therefore falsy. Relying
        # on an exception here left this message dead for the common case, and
        # an encrypted PDF was reported to the user as "corrupt" instead.
        if not reader.decrypt(""):
            raise DocumentParseError(
                "This PDF is password protected. Remove the password and upload it again.",
                details={"filename": path.name},
            )

    try:
        pages = [
            ParsedPage(page=index, text=clean_text(page.extract_text() or ""))
            for index, page in enumerate(reader.pages, start=1)
        ]
    except pdf_failures as exc:
        raise DocumentParseError(
            "The PDF could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    return [page for page in pages if page.text]


def _parse_docx(path: Path) -> list[ParsedPage]:
    """Extract text from a DOCX, flattening paragraphs and table rows."""
    from docx import Document as DocxDocument

    try:
        document = DocxDocument(str(path))
    except Exception as exc:
        raise DocumentParseError(
            "The Word document could not be read. It may be corrupt.",
            details={"filename": path.name},
        ) from exc

    blocks = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))

    return [ParsedPage(page=None, text=clean_text("\n".join(blocks)))]


def parse_document(path: Path, file_type: str) -> list[ParsedPage]:
    """Extract cleaned text from a document, one entry per page where available.

    Raises DocumentParseError for a missing file, an unsupported extension,
    a corrupt file, or a document containing no readable text.
    """
    extension = file_type.lower().lstrip(".")
    if extension not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError(
            f"Unsupported file type '{extension}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.",
            details={"filename": path.name},
        )

    if not path.is_file():
        raise DocumentParseError("File not found.", details={"path": str(path)})

    if extension == "pdf":
        pages = _parse_pdf(path)
    elif extension == "docx":
        pages = _parse_docx(path)
    elif extension in {"md", "markdown"}:
        pages = [ParsedPage(page=None, text=clean_text(_strip_markdown(_read_text_file(path))))]
    else:
        pages = [ParsedPage(page=None, text=clean_text(_read_text_file(path)))]

    pages = [page for page in pages if page.text.strip()]
    if not pages:
        raise DocumentParseError(
            "The document contains no readable text. "
            "If it is a scanned PDF, it needs OCR before upload.",
            details={"filename": path.name},
        )

    logger.info("parsed %s (%s) into %d page(s)", path.name, extension, len(pages))
    return pages
```

The scanned-PDF message matters: an image-only PDF parses "successfully" into empty strings, and without this check it would silently produce a document with zero chunks that answers every question with "no evidence found".

- [ ] **Step 6: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_parsers.py -v
```

Expected: 13 passed.

- [ ] **Step 7: Commit**

```powershell
git add backend samples
git commit -m "feat(rag): PDF/DOCX/TXT/MD parsers, text cleaning, sample documents"
```

---

## Task 8: Section-aware chunking

**Files:**
- Create: `backend/app/rag/chunker.py`, `backend/tests/test_chunker.py`

**Interfaces:**
- Consumes: `ParsedPage` from Task 7, `get_settings()`
- Produces: `Chunk` dataclass with `index: int`, `content: str`, `section: str | None`,
  `page: int | None`; and
  `chunk_pages(pages: list[ParsedPage], document_type: DocumentType, chunk_size: int | None = None, chunk_overlap: int | None = None) -> list[Chunk]`

- [ ] **Step 1: Write the failing test — `backend/tests/test_chunker.py`**

```python
"""Chunking must respect section boundaries, not just character counts."""
from app.models import DocumentType
from app.rag.chunker import Chunk, chunk_pages
from app.rag.parsers import ParsedPage

RESUME = """ALEX MORGAN
Backend Engineer

SKILLS
Java, Spring Boot, MySQL, AWS, REST APIs

EXPERIENCE
Software Engineer at Nimbus Systems from 2022 to present.
Built twelve REST endpoints in Spring Boot.

PROJECTS
Travel and Tourism Booking Platform using Spring Boot and MySQL.

EDUCATION
B.Tech Computer Science, JNTU Hyderabad, 2021

CERTIFICATIONS
AWS Certified Cloud Practitioner
"""

JOB_DESCRIPTION = """Associate Backend Engineer

RESPONSIBILITIES
Design and operate REST APIs across client products.

REQUIRED SKILLS
Java and Spring Boot. MySQL. Docker and Kubernetes.

PREFERRED QUALIFICATIONS
Kafka, AWS, Temporal.
"""


def _sections(chunks: list[Chunk]) -> set[str]:
    return {chunk.section for chunk in chunks if chunk.section}


def test_resume_sections_are_detected() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    found = _sections(chunks)
    assert {"Skills", "Experience", "Projects", "Education", "Certifications"} <= found


def test_job_description_sections_are_detected() -> None:
    chunks = chunk_pages(
        [ParsedPage(page=None, text=JOB_DESCRIPTION)], DocumentType.JOB_DESCRIPTION
    )
    found = _sections(chunks)
    assert {"Responsibilities", "Requirements", "Qualifications"} <= found


def test_skills_and_education_do_not_share_a_chunk() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    for chunk in chunks:
        assert not ("Java, Spring Boot" in chunk.content and "B.Tech" in chunk.content)


def test_indexes_are_contiguous_from_zero() -> None:
    chunks = chunk_pages([ParsedPage(page=1, text=RESUME)], DocumentType.RESUME)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_page_number_is_carried_through() -> None:
    chunks = chunk_pages([ParsedPage(page=7, text=RESUME)], DocumentType.RESUME)
    assert all(chunk.page == 7 for chunk in chunks)


def test_long_section_is_split_and_keeps_its_label() -> None:
    body = "Built REST endpoints in Spring Boot. " * 120
    pages = [ParsedPage(page=1, text=f"EXPERIENCE\n{body}")]
    chunks = chunk_pages(pages, DocumentType.RESUME, chunk_size=400, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(chunk.section == "Experience" for chunk in chunks)


def test_split_chunks_respect_the_size_limit() -> None:
    body = "Spring Boot and MySQL experience. " * 200
    chunks = chunk_pages(
        [ParsedPage(page=1, text=f"EXPERIENCE\n{body}")],
        DocumentType.RESUME, chunk_size=300, chunk_overlap=40,
    )
    assert all(len(chunk.content) <= 360 for chunk in chunks)


def test_text_with_no_headings_still_chunks() -> None:
    chunks = chunk_pages(
        [ParsedPage(page=None, text="Just some prose with no headings at all.")],
        DocumentType.OTHER,
    )
    assert len(chunks) == 1
    assert chunks[0].section is None


def test_empty_pages_produce_no_chunks() -> None:
    assert chunk_pages([ParsedPage(page=1, text="   ")], DocumentType.RESUME) == []


def test_multiple_pages_produce_continuous_indexes() -> None:
    pages = [ParsedPage(page=1, text=RESUME), ParsedPage(page=2, text=RESUME)]
    chunks = chunk_pages(pages, DocumentType.RESUME)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert {chunk.page for chunk in chunks} == {1, 2}


def test_heading_variants_are_recognised() -> None:
    for heading in ["TECHNICAL SKILLS", "Core Skills", "Skills & Tools", "Skills:"]:
        chunks = chunk_pages(
            [ParsedPage(page=1, text=f"{heading}\nJava and Python")], DocumentType.RESUME
        )
        assert chunks[0].section == "Skills", heading
```

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_chunker.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.chunker'`.

- [ ] **Step 3: Write `backend/app/rag/chunker.py`**

```python
"""Section-aware chunking.

Blind fixed-size splitting produces citations that read "chunk 7", which are
useless to a reader. This module detects the semantic section a passage came
from first, splits only within that section, and carries the label through to
retrieval so a citation can read "Resume.pdf — Skills".
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import get_settings
from app.models import DocumentType
from app.rag.parsers import ParsedPage

logger = logging.getLogger(__name__)

# Canonical section -> patterns that introduce it. Order matters: the first
# match wins, so more specific labels must precede more general ones.
_SECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Skills", re.compile(r"^(technical\s+|core\s+|key\s+)?skills?(\s*[&/and]+\s*\w+)?$")),
    ("Experience", re.compile(r"^(work\s+|professional\s+|employment\s+)?experience$")),
    ("Experience", re.compile(r"^(employment|work)\s+history$")),
    ("Education", re.compile(r"^education(al)?(\s+background)?$")),
    ("Projects", re.compile(r"^(key\s+|personal\s+|academic\s+)?projects?$")),
    ("Certifications", re.compile(r"^certifications?(\s+(and|&)\s+licen[cs]es)?$")),
    ("Certifications", re.compile(r"^licen[cs]es?(\s+(and|&)\s+certifications?)?$")),
    ("Summary", re.compile(r"^(professional\s+)?(summary|profile|objective|about( me)?)$")),
    ("Achievements", re.compile(r"^(achievements?|accomplishments?|awards?)$")),
    ("Publications", re.compile(r"^publications?$")),
    ("Responsibilities", re.compile(r"^(key\s+)?responsibilities$")),
    ("Responsibilities", re.compile(r"^(what you.?ll do|the role|role overview|about the role)$")),
    ("Requirements", re.compile(r"^(required\s+)?(skills?|requirements?|must[- ]haves?)$")),
    ("Requirements", re.compile(r"^(minimum|basic)\s+(qualifications?|requirements?)$")),
    ("Requirements", re.compile(r"^what (we.?re looking for|you.?ll need)$")),
    ("Qualifications", re.compile(r"^(preferred|desired|nice[- ]to[- ]have)\s*(qualifications?|skills?)?$")),
    ("Qualifications", re.compile(r"^qualifications?$")),
    ("Benefits", re.compile(r"^(benefits|perks|compensation|what we offer)$")),
    ("Company", re.compile(r"^(about (us|the company)|company( overview| info(rmation)?)?|culture)$")),
]

_MAX_HEADING_WORDS = 6
_MAX_HEADING_CHARS = 60
_TRAILING_PUNCTUATION = re.compile(r"[:\-–—\s]+$")


@dataclass(frozen=True)
class Chunk:
    """One retrievable passage with the provenance a citation needs."""

    index: int
    content: str
    section: Optional[str]
    page: Optional[int]


def _match_section(line: str) -> Optional[str]:
    """Return the canonical section name if this line is a heading."""
    stripped = line.strip()
    if not stripped or len(stripped) > _MAX_HEADING_CHARS:
        return None
    if len(stripped.split()) > _MAX_HEADING_WORDS:
        return None

    normalised = _TRAILING_PUNCTUATION.sub("", stripped).strip().lower()
    if not normalised:
        return None

    for name, pattern in _SECTION_PATTERNS:
        if pattern.match(normalised):
            return name
    return None


def _split_into_sections(text: str) -> list[tuple[Optional[str], str]]:
    """Partition text into (section_name, body) pairs in document order."""
    sections: list[tuple[Optional[str], list[str]]] = []
    current_name: Optional[str] = None
    current_body: list[str] = []

    for line in text.split("\n"):
        matched = _match_section(line)
        if matched is not None:
            if current_body:
                sections.append((current_name, current_body))
            current_name = matched
            current_body = []
        else:
            current_body.append(line)

    if current_body:
        sections.append((current_name, current_body))

    return [
        (name, "\n".join(body).strip())
        for name, body in sections
        if "\n".join(body).strip()
    ]


def chunk_pages(
    pages: list[ParsedPage],
    document_type: DocumentType,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> list[Chunk]:
    """Split parsed pages into section-labelled chunks with contiguous indexes.

    Sections are detected first and never merged across a boundary, so a
    Skills block and an Education block cannot land in the same chunk. Only
    oversized sections are split, using a recursive character splitter that
    prefers paragraph then sentence boundaries.
    """
    settings = get_settings()
    size = chunk_size if chunk_size is not None else settings.chunk_size
    overlap = chunk_overlap if chunk_overlap is not None else settings.chunk_overlap

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", ". ", "; ", ", ", " ", ""],
        length_function=len,
        keep_separator=False,
    )

    chunks: list[Chunk] = []
    index = 0

    for parsed_page in pages:
        if not parsed_page.text.strip():
            continue

        for section_name, body in _split_into_sections(parsed_page.text):
            for piece in splitter.split_text(body):
                content = piece.strip()
                if not content:
                    continue
                chunks.append(
                    Chunk(
                        index=index,
                        content=content,
                        section=section_name,
                        page=parsed_page.page,
                    )
                )
                index += 1

    logger.info(
        "chunked %d page(s) of %s into %d chunk(s)",
        len(pages), document_type.value, len(chunks),
    )
    return chunks
```

- [ ] **Step 4: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_chunker.py -v
```

Expected: 11 passed.

- [ ] **Step 5: Sanity-check against the real sample documents**

```powershell
.venv\Scripts\python.exe -c @'
from pathlib import Path
from app.models import DocumentType
from app.rag.parsers import parse_document
from app.rag.chunker import chunk_pages
pages = parse_document(Path("../samples/sample_resume.txt"), "txt")
for c in chunk_pages(pages, DocumentType.RESUME):
    print(f"[{c.index}] {c.section!r}: {c.content[:60]!r}")
'@
```

Expected: chunks labelled `Summary`, `Skills`, `Experience`, `Projects`, `Education`, `Certifications`. If any label is `None` that should have matched, add its pattern to `_SECTION_PATTERNS` and re-run.

- [ ] **Step 6: Commit**

```powershell
git add backend
git commit -m "feat(rag): section-aware chunking with labelled provenance"
```

---

## Task 9: Embedder behind an interface

**Files:**
- Create: `backend/app/rag/embedder.py`, `backend/tests/test_embedder.py`

**Interfaces:**
- Consumes: `get_settings()`, `EmbeddingError`
- Produces: `Embedder` protocol with `embed_documents(texts: list[str]) -> list[list[float]]`,
  `embed_query(text: str) -> list[float]`, and property `dimension: int`;
  implementations `HuggingFaceEmbedder` and `FakeEmbedder(dimension: int = 32)`;
  factory `get_embedder() -> Embedder` (cached).

- [ ] **Step 1: Write the failing test — `backend/tests/test_embedder.py`**

```python
"""The embedder contract, verified against the fake so tests stay fast."""
import math

import pytest

from app.core.exceptions import EmbeddingError
from app.rag.embedder import Embedder, FakeEmbedder


@pytest.fixture()
def embedder() -> Embedder:
    return FakeEmbedder(dimension=32)


def test_embeds_a_batch_with_one_vector_per_text(embedder: Embedder) -> None:
    vectors = embedder.embed_documents(["Java Spring Boot", "MySQL indexing"])
    assert len(vectors) == 2
    assert all(len(vector) == embedder.dimension for vector in vectors)


def test_vectors_are_unit_length(embedder: Embedder) -> None:
    vector = embedder.embed_query("Kubernetes")
    assert math.isclose(math.sqrt(sum(v * v for v in vector)), 1.0, rel_tol=1e-6)


def test_embedding_is_deterministic(embedder: Embedder) -> None:
    assert embedder.embed_query("Spring Boot") == embedder.embed_query("Spring Boot")


def test_different_text_gives_different_vectors(embedder: Embedder) -> None:
    assert embedder.embed_query("Java") != embedder.embed_query("Kubernetes")


def test_empty_batch_returns_empty_list(embedder: Embedder) -> None:
    assert embedder.embed_documents([]) == []


def test_empty_query_is_rejected(embedder: Embedder) -> None:
    with pytest.raises(EmbeddingError, match="empty"):
        embedder.embed_query("   ")


@pytest.mark.slow
def test_real_model_produces_384_dimensions() -> None:
    """Downloads the model on first run. Deselect with -m 'not slow'."""
    from app.rag.embedder import HuggingFaceEmbedder

    real = HuggingFaceEmbedder()
    vector = real.embed_query("Spring Boot REST API")
    assert real.dimension == 384
    assert len(vector) == 384
```

- [ ] **Step 2: Register the `slow` marker in `backend/pytest.ini`**

```ini
[pytest]
testpaths = tests
asyncio_default_fixture_loop_scope = function
markers =
    slow: tests that download a model or call a network service
```

`asyncio_default_fixture_loop_scope` is set explicitly because pytest-asyncio emits a
`PytestDeprecationWarning` on every run without it, which breaks the pristine-output rule.

There is deliberately no blanket `filterwarnings = ignore::DeprecationWarning`. Suppressing
every deprecation would hide real SQLAlchemy 2.x and Pydantic warnings in later tasks and
turn "pristine output" into a rubber stamp. If a specific third-party warning proves
genuinely unfixable, add a narrow `ignore:<message>:<category>` entry for that one warning
with a comment explaining why.

This file already exists — Task 1 creates it, because the warning otherwise pollutes every
test run from Task 1 onward. Confirm its contents match the block above and that the `slow`
marker is registered, rather than rewriting it.

- [ ] **Step 3: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_embedder.py -v -m "not slow"
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.embedder'`.

- [ ] **Step 4: Write `backend/app/rag/embedder.py`**

```python
"""Embedding generation behind a narrow interface.

The interface exists so tests inject a deterministic fake instead of loading a
90MB transformer, and so the model can be swapped through configuration.
"""
from __future__ import annotations

import hashlib
import logging
import math
import struct
from functools import lru_cache
from typing import TYPE_CHECKING, Optional, Protocol, runtime_checkable

from app.core.config import get_settings
from app.core.exceptions import EmbeddingError

if TYPE_CHECKING:  # import only for typing; the runtime import stays lazy
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Errors that mean *our* code is wrong, not that the model or network failed.
# They are re-raised untouched so a typo cannot masquerade as an outage.
_PROGRAMMING_ERRORS = (NameError, AttributeError)


@runtime_checkable
class Embedder(Protocol):
    """Anything that turns text into unit-length vectors."""

    @property
    def dimension(self) -> int:
        """Length of every vector this embedder produces."""
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of passages."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single search query."""
        ...


def _normalise(vector: list[float]) -> list[float]:
    """Scale a vector to unit length so cosine distance behaves predictably."""
    magnitude = math.sqrt(sum(value * value for value in vector))
    if magnitude == 0.0:
        return vector
    return [value / magnitude for value in vector]


class HuggingFaceEmbedder:
    """sentence-transformers on CPU. The model loads lazily on first use."""

    def __init__(self, model_name: Optional[str] = None) -> None:
        self._model_name = model_name or get_settings().embedding_model
        self._model = None
        self._dimension: Optional[int] = None

    def _load(self) -> "SentenceTransformer":
        """Load the transformer once, converting any failure into EmbeddingError."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("loading embedding model %s", self._model_name)
                self._model = SentenceTransformer(self._model_name, device="cpu")
                self._dimension = int(self._model.get_sentence_embedding_dimension())
                logger.info("embedding model ready, dimension=%d", self._dimension)
            except _PROGRAMMING_ERRORS:
                raise
            except Exception as exc:
                raise EmbeddingError(
                    "The embedding model could not be loaded. "
                    "Check EMBEDDING_MODEL and network access for the first download.",
                    details={"model": self._model_name},
                ) from exc
        return self._model

    @property
    def dimension(self) -> int:
        """Vector length, determined by loading the model if necessary."""
        self._load()
        assert self._dimension is not None
        return self._dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of passages, normalised to unit length."""
        if not texts:
            return []
        model = self._load()
        try:
            vectors = model.encode(
                texts,
                batch_size=32,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise EmbeddingError(
                "Failed to embed the document.", details={"count": len(texts)}
            ) from exc
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed empty text.")
        return self.embed_documents([text])[0]


class FakeEmbedder:
    """Deterministic hash-based embedder for tests. No model, no network.

    Vectors are meaningless semantically but stable and unit length, which is
    all the storage and retrieval mechanics need in order to be tested.
    """

    def __init__(self, dimension: int = 32) -> None:
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        """Configured vector length."""
        return self._dimension

    def _vector_for(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.strip().lower().encode("utf-8")).digest()
        raw: list[float] = []
        counter = 0
        while len(raw) < self._dimension:
            block = hashlib.sha256(digest + struct.pack("<I", counter)).digest()
            for offset in range(0, len(block), 4):
                if len(raw) >= self._dimension:
                    break
                (value,) = struct.unpack("<I", block[offset : offset + 4])
                raw.append((value / 2**31) - 1.0)
            counter += 1
        return _normalise(raw)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch deterministically."""
        return [self._vector_for(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed one query deterministically."""
        if not text or not text.strip():
            raise EmbeddingError("Cannot embed empty text.")
        return self._vector_for(text)


@lru_cache
def get_embedder() -> Embedder:
    """Return the process-wide embedder. Cached so the model loads once."""
    return HuggingFaceEmbedder()
```

- [ ] **Step 5: Run the fast tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_embedder.py -v -m "not slow"
```

Expected: 6 passed, 1 deselected.

- [ ] **Step 6: Run the slow test once to warm the model cache**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_embedder.py -v -m slow
```

Expected: 1 passed. First run downloads ~90MB into the Hugging Face cache and may take a few minutes. Every later run is fast.

- [ ] **Step 7: Commit**

```powershell
git add backend
git commit -m "feat(rag): embedder protocol with HF and deterministic fake"
```

---

## Task 10: ChromaDB wrapper — the user-isolation choke point

**Files:**
- Create: `backend/app/rag/vector_store.py`, `backend/tests/test_vector_store.py`

**Interfaces:**
- Consumes: `Embedder`, `get_settings()`, `VectorStoreError`
- Produces: `StoredChunk` dataclass (`chunk_id`, `document_id`, `filename`,
  `document_type`, `section`, `page`, `content`, `similarity`, `embedding`);
  `VectorStore(embedder: Embedder, persist_directory: str | None = None, collection_name: str | None = None)`
  with `add_chunks(user_id, document_id, filename, document_type, chunks) -> int`,
  `search(user_id, query, n_results, document_types=None, document_ids=None) -> list[StoredChunk]`,
  `delete_document(user_id, document_id) -> None`, `delete_user(user_id) -> None`,
  `count(user_id) -> int`

- [ ] **Step 1: Write the failing test — `backend/tests/test_vector_store.py`**

```python
"""Storage, retrieval, and the guarantee that users cannot see each other."""
from pathlib import Path

import pytest

from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    return VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="test_chunks",
    )


def _chunks(*pairs: tuple[str, str]) -> list[Chunk]:
    return [
        Chunk(index=i, content=content, section=section, page=1)
        for i, (content, section) in enumerate(pairs)
    ]


def test_add_returns_the_number_stored(store: VectorStore) -> None:
    added = store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills"), ("B.Tech CSE", "Education")),
    )
    assert added == 2
    assert store.count(user_id=1) == 2


def test_search_returns_metadata_for_citations(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills")),
    )
    results = store.search(user_id=1, query="Java and Spring Boot", n_results=5)
    assert len(results) == 1
    hit = results[0]
    assert hit.chunk_id == "10:0"
    assert hit.filename == "resume.pdf"
    assert hit.section == "Skills"
    assert hit.document_type == "resume"
    assert hit.page == 1
    assert 0.0 <= hit.similarity <= 1.0


def test_user_two_cannot_see_user_ones_chunks(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="alice.pdf", document_type="resume",
        chunks=_chunks(("Alice knows Kubernetes", "Skills")),
    )
    store.add_chunks(
        user_id=2, document_id=20, filename="bob.pdf", document_type="resume",
        chunks=_chunks(("Bob knows COBOL", "Skills")),
    )

    results = store.search(user_id=2, query="Alice knows Kubernetes", n_results=10)
    assert all(hit.document_id == 20 for hit in results)
    assert not any("Alice" in hit.content for hit in results)


def test_empty_store_returns_no_results(store: VectorStore) -> None:
    assert store.search(user_id=1, query="anything", n_results=5) == []


def test_filter_by_document_type(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java and Spring Boot", "Skills")),
    )
    store.add_chunks(
        user_id=1, document_id=11, filename="jd.pdf", document_type="job_description",
        chunks=_chunks(("Requires Kubernetes", "Requirements")),
    )

    results = store.search(
        user_id=1, query="Java", n_results=10, document_types=["job_description"]
    )
    assert {hit.document_type for hit in results} == {"job_description"}


def test_delete_document_removes_only_that_document(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java", "Skills")),
    )
    store.add_chunks(
        user_id=1, document_id=11, filename="jd.pdf", document_type="job_description",
        chunks=_chunks(("Kubernetes", "Requirements")),
    )

    store.delete_document(user_id=1, document_id=10)
    assert store.count(user_id=1) == 1
    assert all(hit.document_id == 11 for hit in store.search(user_id=1, query="x", n_results=10))


def test_delete_document_cannot_delete_another_users(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="alice.pdf", document_type="resume",
        chunks=_chunks(("Alice", "Skills")),
    )
    store.delete_document(user_id=2, document_id=10)
    assert store.count(user_id=1) == 1


def test_reingesting_a_document_replaces_its_chunks(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("old text", "Skills"), ("more old", "Experience")),
    )
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("new text", "Skills")),
    )
    assert store.count(user_id=1) == 1


def test_adding_no_chunks_is_a_no_op(store: VectorStore) -> None:
    assert store.add_chunks(
        user_id=1, document_id=10, filename="r.pdf", document_type="resume", chunks=[]
    ) == 0


def test_embeddings_are_returned_for_mmr(store: VectorStore) -> None:
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=_chunks(("Java", "Skills")),
    )
    hit = store.search(user_id=1, query="Java", n_results=5)[0]
    assert len(hit.embedding) == 32
```

`test_user_two_cannot_see_user_ones_chunks` is the single most important test in the backend. If it ever fails, stop and fix it before anything else.

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_vector_store.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.vector_store'`.

- [ ] **Step 3: Write `backend/app/rag/vector_store.py`**

```python
"""ChromaDB wrapper. Every query in the system passes through this class.

User isolation is enforced in exactly one place, `_build_where`. No caller can
issue a Chroma query without a user_id filter, because no caller talks to the
collection directly.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

from app.core.config import get_settings
from app.core.exceptions import VectorStoreError
from app.rag.chunker import Chunk
from app.rag.embedder import Embedder

if TYPE_CHECKING:  # typing only; the runtime chromadb import stays lazy
    from chromadb.api.models.Collection import Collection

logger = logging.getLogger(__name__)

# Errors that mean *our* code is wrong, not that Chroma failed. Re-raised
# untouched so a bug — especially one inside _build_where, the isolation
# choke point — cannot be reported to the user as an infrastructure outage.
_PROGRAMMING_ERRORS = (NameError, AttributeError)


@dataclass(frozen=True)
class StoredChunk:
    """A retrieved chunk with everything a citation and MMR need."""

    chunk_id: str
    document_id: int
    filename: str
    document_type: str
    section: Optional[str]
    page: Optional[int]
    content: str
    similarity: float
    embedding: list[float] = field(default_factory=list)


class VectorStore:
    """Persistent Chroma collection holding one embedding per chunk."""

    def __init__(
        self,
        embedder: Embedder,
        persist_directory: Optional[str] = None,
        collection_name: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self._embedder = embedder
        self._persist_directory = persist_directory or settings.chroma_persist_directory
        self._collection_name = collection_name or settings.chroma_collection
        self._collection = None

    def _get_collection(self) -> "Collection":
        """Open the persistent collection, creating it on first use."""
        if self._collection is None:
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                client = chromadb.PersistentClient(
                    path=self._persist_directory,
                    settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False),
                )
                self._collection = client.get_or_create_collection(
                    name=self._collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                raise VectorStoreError(
                    "The vector store could not be opened.",
                    details={"path": self._persist_directory},
                ) from exc
        return self._collection

    @staticmethod
    def _build_where(user_id: int, **filters: Any) -> dict[str, Any]:
        """Build a Chroma filter that ALWAYS constrains user_id.

        This is the isolation choke point. Chroma requires an explicit $and
        once more than one condition is present, so conditions are always
        assembled here rather than by callers.
        """
        conditions: list[dict[str, Any]] = [{"user_id": {"$eq": user_id}}]

        for key, value in filters.items():
            if value is None:
                continue
            if isinstance(value, (list, tuple, set)):
                values = list(value)
                if not values:
                    continue
                conditions.append({key: {"$in": values}})
            else:
                conditions.append({key: {"$eq": value}})

        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def add_chunks(
        self,
        user_id: int,
        document_id: int,
        filename: str,
        document_type: str,
        chunks: list[Chunk],
    ) -> int:
        """Embed and store chunks, replacing any previous run for this document."""
        if not chunks:
            return 0

        self.delete_document(user_id=user_id, document_id=document_id)

        collection = self._get_collection()
        contents = [chunk.content for chunk in chunks]
        embeddings = self._embedder.embed_documents(contents)

        ids = [f"{document_id}:{chunk.index}" for chunk in chunks]
        metadatas: list[dict[str, Any]] = [
            {
                "user_id": user_id,
                "document_id": document_id,
                "document_type": document_type,
                "filename": filename,
                "chunk_id": f"{document_id}:{chunk.index}",
                "chunk_index": chunk.index,
                "section": chunk.section or "",
                "page": chunk.page if chunk.page is not None else -1,
            }
            for chunk in chunks
        ]

        try:
            collection.add(
                ids=ids, embeddings=embeddings, documents=contents, metadatas=metadatas
            )
            # Chroma silently DROPS a row whose id already exists rather than
            # raising, so a bare `return len(ids)` would report success for
            # data that was never stored. Read the ids back and confirm they
            # belong to this user before claiming the write succeeded.
            stored = collection.get(ids=ids, include=["metadatas"])
        except _PROGRAMMING_ERRORS:
            raise
        except Exception as exc:
            raise VectorStoreError(
                "Failed to store document vectors.", details={"document_id": document_id}
            ) from exc

        stored_metadatas = stored.get("metadatas") or []
        persisted = sum(
            1 for metadata in stored_metadatas if metadata.get("user_id") == user_id
        )
        if persisted != len(ids):
            raise VectorStoreError(
                "The vector store did not persist every chunk of this document.",
                details={"document_id": document_id, "expected": len(ids), "stored": persisted},
            )

        logger.info("stored %d vector(s) for document %s", len(ids), document_id)
        return len(ids)

    def search(
        self,
        user_id: int,
        query: str,
        n_results: int,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> list[StoredChunk]:
        """Return the nearest chunks belonging to this user, most similar first."""
        collection = self._get_collection()
        try:
            total = collection.count()
        except Exception as exc:
            raise VectorStoreError("The vector store is unavailable.") from exc

        if total == 0:
            return []

        query_embedding = self._embedder.embed_query(query)
        where = self._build_where(
            user_id, document_type=document_types, document_id=document_ids
        )

        try:
            raw = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, total),
                where=where,
                include=["documents", "metadatas", "distances", "embeddings"],
            )
        except Exception as exc:
            raise VectorStoreError("The vector search failed.") from exc

        return self._to_stored_chunks(raw)

    @staticmethod
    def _to_stored_chunks(raw: dict[str, Any]) -> list[StoredChunk]:
        """Flatten Chroma's batched response into StoredChunk objects.

        Chroma returns cosine *distance*; similarity is 1 - distance, clamped
        because floating point occasionally yields a hair below zero.
        """
        documents = (raw.get("documents") or [[]])[0]
        metadatas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        # chromadb 1.x returns embeddings as numpy arrays. A plain truthiness
        # test on one raises "truth value of an array is ambiguous", so length
        # and None are checked explicitly.
        embeddings_raw = raw.get("embeddings")
        if embeddings_raw is not None and len(embeddings_raw) > 0:
            embeddings = embeddings_raw[0]
        else:
            embeddings = [[] for _ in documents]

        results: list[StoredChunk] = []
        for content, metadata, distance, embedding in zip(
            documents, metadatas, distances, embeddings
        ):
            page = metadata.get("page", -1)
            section = metadata.get("section") or None
            results.append(
                StoredChunk(
                    chunk_id=str(metadata.get("chunk_id", "")),
                    document_id=int(metadata.get("document_id", 0)),
                    filename=str(metadata.get("filename", "")),
                    document_type=str(metadata.get("document_type", "other")),
                    section=section,
                    page=None if page in (-1, None) else int(page),
                    content=content,
                    similarity=max(0.0, min(1.0, 1.0 - float(distance))),
                    embedding=list(embedding) if embedding is not None else [],
                )
            )
        return results

    def delete_document(self, user_id: int, document_id: int) -> None:
        """Delete one document's vectors, scoped to its owner."""
        collection = self._get_collection()
        try:
            collection.delete(where=self._build_where(user_id, document_id=document_id))
        except Exception as exc:
            raise VectorStoreError(
                "Failed to delete document vectors.", details={"document_id": document_id}
            ) from exc

    def delete_user(self, user_id: int) -> None:
        """Delete every vector belonging to a user."""
        collection = self._get_collection()
        try:
            collection.delete(where=self._build_where(user_id))
        except Exception as exc:
            raise VectorStoreError("Failed to delete user vectors.") from exc

    def count(self, user_id: int) -> int:
        """Number of stored chunks for one user."""
        collection = self._get_collection()
        try:
            result = collection.get(where=self._build_where(user_id), include=[])
        except Exception as exc:
            raise VectorStoreError("Failed to count user vectors.") from exc
        return len(result.get("ids", []))
```

- [ ] **Step 4: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_vector_store.py -v
```

Expected: 10 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend
git commit -m "feat(rag): Chroma wrapper with single-point user isolation"
```

---

## Task 11: Document upload, processing pipeline, and management routes

**Files:**
- Create: `backend/app/schemas/document.py`, `backend/app/services/document_service.py`, `backend/app/api/documents.py`, `backend/tests/test_documents_api.py`
- Modify: `backend/main.py` (mount the documents router), `backend/tests/conftest.py` (mount it in the fixture and override the vector store)

**Interfaces:**
- Consumes: `parse_document`, `chunk_pages`, `VectorStore`, `Document`, `DocumentChunk`, `CurrentUser`
- Produces:
  - Schemas `DocumentResponse`, `DocumentListResponse`, `DocumentDetailResponse`, `ChunkPreview`
  - `DocumentService(db, vector_store)` with `create_from_upload(user, filename, content, document_type) -> Document`,
    `process(document_id, user_id) -> Document`, `list_for_user(user_id, document_type=None, search=None) -> list[Document]`,
    `get_for_user(document_id, user_id) -> Document`, `delete_for_user(document_id, user_id) -> None`
  - Routes `POST /api/documents/upload`, `GET /api/documents`, `GET /api/documents/{id}`, `DELETE /api/documents/{id}`
  - Dependency `get_vector_store() -> VectorStore` in `app/deps.py`

- [ ] **Step 1: Add the vector-store dependency to `backend/app/deps.py`**

Append to the file:

```python
from functools import lru_cache

from app.rag.embedder import get_embedder
from app.rag.vector_store import VectorStore


@lru_cache
def _vector_store_singleton() -> VectorStore:
    return VectorStore(embedder=get_embedder())


def get_vector_store() -> VectorStore:
    """Return the process-wide vector store. Overridden in tests."""
    return _vector_store_singleton()


Store = Annotated[VectorStore, Depends(get_vector_store)]
```

- [ ] **Step 2: Write the failing test — `backend/tests/test_documents_api.py`**

```python
"""Upload, processing, listing, isolation, and deletion."""
import io

from fastapi.testclient import TestClient

UPLOAD = "/api/documents/upload"
LIST = "/api/documents"

RESUME = b"""SKILLS
Java, Spring Boot, MySQL, AWS

EXPERIENCE
Software Engineer at Nimbus. Built REST endpoints in Spring Boot.

EDUCATION
B.Tech Computer Science, 2021
"""


def _upload(client: TestClient, name: str = "resume.txt", data: bytes = RESUME,
            document_type: str = "resume"):
    return client.post(
        UPLOAD,
        files={"file": (name, io.BytesIO(data), "text/plain")},
        data={"document_type": document_type},
    )


def test_upload_requires_authentication(client: TestClient) -> None:
    assert _upload(client).status_code == 401


def test_upload_processes_and_reports_chunks(auth_client: TestClient) -> None:
    response = _upload(auth_client)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["processing_status"] == "completed"
    assert body["chunk_count"] >= 3
    assert body["document_type"] == "resume"
    assert body["filename"] == "resume.txt"


def test_unsupported_file_type_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="virus.exe", data=b"MZ\x90\x00")
    assert response.status_code == 422
    assert response.json()["error"]["code"] in {"document_parse_error", "validation_error"}


def test_empty_file_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="empty.txt", data=b"   \n  ")
    assert response.status_code == 422


def test_oversized_file_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, name="huge.txt", data=b"x" * (11 * 1024 * 1024))
    assert response.status_code == 400
    assert "size" in response.json()["error"]["message"].lower()


def test_invalid_document_type_is_rejected(auth_client: TestClient) -> None:
    response = _upload(auth_client, document_type="not_a_type")
    assert response.status_code == 422


def test_list_returns_uploaded_documents(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(LIST).json()
    assert body["total"] == 2


def test_list_filters_by_type(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(f"{LIST}?document_type=job_description").json()
    assert body["total"] == 1
    assert body["items"][0]["document_type"] == "job_description"


def test_list_searches_by_filename(auth_client: TestClient) -> None:
    _upload(auth_client)
    _upload(auth_client, name="jd.txt", data=b"REQUIRED SKILLS\nKubernetes",
            document_type="job_description")

    body = auth_client.get(f"{LIST}?search=jd").json()
    assert body["total"] == 1


def test_detail_includes_chunk_previews(auth_client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]
    body = auth_client.get(f"{LIST}/{document_id}").json()
    assert body["id"] == document_id
    assert len(body["chunks"]) >= 3
    assert any(chunk["section"] == "Skills" for chunk in body["chunks"])


def test_another_user_cannot_read_the_document(auth_client: TestClient, client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "mallory@example.com", "password": "Str0ngPass!", "full_name": "M"},
    ).json()["access_token"]

    response = client.get(f"{LIST}/{document_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404


def test_another_user_cannot_delete_the_document(auth_client: TestClient, client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "mallory2@example.com", "password": "Str0ngPass!", "full_name": "M"},
    ).json()["access_token"]

    response = client.delete(f"{LIST}/{document_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404
    assert auth_client.get(f"{LIST}/{document_id}").status_code == 200


def test_delete_removes_document_and_chunks(auth_client: TestClient) -> None:
    document_id = _upload(auth_client).json()["id"]
    assert auth_client.delete(f"{LIST}/{document_id}").status_code == 204
    assert auth_client.get(f"{LIST}/{document_id}").status_code == 404
    assert auth_client.get(LIST).json()["total"] == 0


def test_missing_document_is_404(auth_client: TestClient) -> None:
    assert auth_client.get(f"{LIST}/9999").status_code == 404
```

- [ ] **Step 3: Extend `backend/tests/conftest.py`**

Replace the `client` fixture body's router block and add a vector-store override. The new `client` fixture reads:

```python
@pytest.fixture()
def client(db: Session, tmp_path: Path) -> Iterator[TestClient]:
    """A TestClient bound to the test database and a throwaway vector store.

    Routers are NOT mounted here — `create_app()` already mounts them all.
    Only dependencies are overridden.
    """
    application = create_app()

    from app.deps import get_vector_store
    from app.rag.embedder import FakeEmbedder
    from app.rag.vector_store import VectorStore

    test_store = VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="test_chunks",
    )

    def _override_get_db() -> Iterator[Session]:
        yield db

    application.dependency_overrides[get_db] = _override_get_db
    application.dependency_overrides[get_vector_store] = lambda: test_store

    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()
```

Also set the upload directory to a temporary path so tests never write into `uploads/`. Add near the top of `conftest.py`, before the `app` imports:

```python
os.environ.setdefault("UPLOAD_DIRECTORY", str(Path(__file__).parent / "_tmp_uploads"))
```

- [ ] **Step 4: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_documents_api.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.documents'`.

- [ ] **Step 5: Write `backend/app/schemas/document.py`**

```python
"""Document request and response contracts."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models import DocumentType, ProcessingStatus


class DocumentResponse(BaseModel):
    """Summary view used in lists and immediately after upload."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    document_type: DocumentType
    file_type: str
    size_bytes: int
    processing_status: ProcessingStatus
    chunk_count: int
    error_message: Optional[str] = None
    upload_date: datetime


class ChunkPreview(BaseModel):
    """One chunk, as shown in the document detail view and citation panel."""

    model_config = ConfigDict(from_attributes=True)

    chunk_id: str
    chunk_index: int
    section: Optional[str]
    page: Optional[int]
    content: str


class DocumentDetailResponse(DocumentResponse):
    """Full view including the chunks produced for this document."""

    chunks: list[ChunkPreview] = []


class DocumentListResponse(BaseModel):
    """A page of documents plus the total count."""

    total: int
    items: list[DocumentResponse]
```

- [ ] **Step 6: Write `backend/app/services/document_service.py`**

```python
"""Upload, ingest, list, and delete documents.

Ingestion runs synchronously inside the upload request. Slice A documents are
small enough that this completes in well under a second with a warm model, and
it keeps the status contract honest: when the response arrives, the document is
genuinely queryable.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError, ValidationError
from app.models import Document, DocumentChunk, DocumentType, ProcessingStatus, User
from app.rag.chunker import chunk_pages
from app.rag.parsers import SUPPORTED_EXTENSIONS, parse_document
from app.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)


class DocumentService:
    """Owns the document lifecycle from bytes on the wire to queryable chunks."""

    def __init__(self, db: Session, vector_store: VectorStore) -> None:
        self._db = db
        self._store = vector_store
        self._settings = get_settings()

    def _upload_dir(self) -> Path:
        directory = Path(self._settings.upload_directory)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def create_from_upload(
        self, user: User, filename: str, content: bytes, document_type: DocumentType
    ) -> Document:
        """Validate, persist to disk, record, then ingest. Returns the document."""
        extension = Path(filename).suffix.lower().lstrip(".")
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValidationError(
                f"Unsupported file type '.{extension}'. "
                f"Supported: {', '.join(sorted('.' + e for e in SUPPORTED_EXTENSIONS))}.",
                details={"filename": filename},
            )

        max_bytes = self._settings.max_upload_mb * 1024 * 1024
        if len(content) > max_bytes:
            raise ValidationError(
                f"File exceeds the maximum size of {self._settings.max_upload_mb} MB.",
                details={"size_bytes": len(content)},
            )
        if not content.strip():
            raise ValidationError("The uploaded file is empty.", details={"filename": filename})

        safe_name = Path(filename).name
        stored_path = self._upload_dir() / f"{user.id}_{uuid.uuid4().hex}_{safe_name}"
        stored_path.write_bytes(content)

        document = Document(
            user_id=user.id,
            filename=safe_name,
            stored_path=str(stored_path),
            document_type=document_type,
            file_type=extension,
            size_bytes=len(content),
            processing_status=ProcessingStatus.PENDING,
        )
        self._db.add(document)
        self._db.commit()
        self._db.refresh(document)
        logger.info("uploaded document id=%s user=%s type=%s",
                    document.id, user.id, document_type.value)

        return self.process(document.id, user.id)

    def process(self, document_id: int, user_id: int) -> Document:
        """Parse, chunk, embed, and index one document. Idempotent per document."""
        document = self.get_for_user(document_id, user_id)

        document.processing_status = ProcessingStatus.PROCESSING
        document.error_message = None
        self._db.commit()

        try:
            pages = parse_document(Path(document.stored_path), document.file_type)
            chunks = chunk_pages(pages, document.document_type)
            if not chunks:
                raise ValidationError(
                    "No chunks could be produced from this document.",
                    details={"filename": document.filename},
                )

            self._db.query(DocumentChunk).filter(
                DocumentChunk.document_id == document.id
            ).delete(synchronize_session=False)

            self._db.add_all(
                DocumentChunk(
                    document_id=document.id,
                    user_id=user_id,
                    chunk_id=f"{document.id}:{chunk.index}",
                    chunk_index=chunk.index,
                    content=chunk.content,
                    section=chunk.section,
                    page=chunk.page,
                )
                for chunk in chunks
            )

            self._store.add_chunks(
                user_id=user_id,
                document_id=document.id,
                filename=document.filename,
                document_type=document.document_type.value,
                chunks=chunks,
            )

            document.chunk_count = len(chunks)
            document.processing_status = ProcessingStatus.COMPLETED
            self._db.commit()
            logger.info("processed document id=%s into %d chunk(s)", document.id, len(chunks))

        except AppError as exc:
            self._db.rollback()
            self._discard_vectors(user_id, document_id)
            document = self.get_for_user(document_id, user_id)
            document.processing_status = ProcessingStatus.FAILED
            document.error_message = exc.message
            document.chunk_count = 0
            self._db.commit()
            logger.warning("processing failed for document %s: %s", document_id, exc.message)
            raise
        except Exception as exc:
            self._db.rollback()
            self._discard_vectors(user_id, document_id)
            document = self.get_for_user(document_id, user_id)
            document.processing_status = ProcessingStatus.FAILED
            document.error_message = "Processing failed unexpectedly."
            document.chunk_count = 0
            self._db.commit()
            logger.exception("unexpected processing failure for document %s", document_id)
            raise AppError("Document processing failed.") from exc

        self._db.refresh(document)
        return document

    def _discard_vectors(self, user_id: int, document_id: int) -> None:
        """Best-effort removal of vectors written before a failure.

        add_chunks may have already succeeded when the database commit fails.
        Without this the row reads FAILED with chunk_count 0 while the content
        is still searchable in Chroma, with no DocumentChunk rows to cite it —
        the two stores disagree and nothing surfaces the disagreement.
        """
        try:
            self._store.delete_document(user_id=user_id, document_id=document_id)
        except Exception:
            logger.critical(
                "orphaned vectors for document %s: processing failed and cleanup "
                "also failed. The vector store and database now disagree.",
                document_id,
            )

    def list_for_user(
        self,
        user_id: int,
        document_type: Optional[DocumentType] = None,
        search: Optional[str] = None,
    ) -> list[Document]:
        """Return this user's documents, newest first, optionally filtered."""
        statement = select(Document).where(Document.user_id == user_id)
        if document_type is not None:
            statement = statement.where(Document.document_type == document_type)
        if search:
            statement = statement.where(Document.filename.ilike(f"%{search}%"))
        statement = statement.order_by(Document.upload_date.desc(), Document.id.desc())
        return list(self._db.execute(statement).scalars().all())

    def get_for_user(self, document_id: int, user_id: int) -> Document:
        """Fetch one document, scoped to its owner.

        A document belonging to someone else raises NotFoundError rather than a
        403, so the endpoint does not reveal that the id exists.
        """
        document = self._db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == user_id)
        ).scalar_one_or_none()
        if document is None:
            raise NotFoundError("Document not found.", details={"document_id": document_id})
        return document

    def get_chunks(self, document_id: int, user_id: int) -> list[DocumentChunk]:
        """Return the chunks of one owned document, in order."""
        self.get_for_user(document_id, user_id)
        return list(
            self._db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == document_id,
                       DocumentChunk.user_id == user_id)
                .order_by(DocumentChunk.chunk_index)
            ).scalars().all()
        )

    def delete_for_user(self, document_id: int, user_id: int) -> None:
        """Delete a document, its chunks, its vectors, and its stored file."""
        document = self.get_for_user(document_id, user_id)

        self._store.delete_document(user_id=user_id, document_id=document_id)

        stored = Path(document.stored_path)
        if stored.is_file():
            try:
                stored.unlink()
            except OSError:
                logger.warning("could not delete file %s", stored)

        try:
            self._db.delete(document)
            self._db.commit()
        except Exception:
            # The vectors and the file are already gone. A failure here leaves
            # a row that still lists and previews normally but can never be
            # retrieved again — invisible unless it is logged loudly.
            self._db.rollback()
            logger.critical(
                "document %s: vectors and file deleted but the database row "
                "survived. It will appear in listings and never be searchable.",
                document_id,
            )
            raise

        logger.info("deleted document id=%s user=%s", document_id, user_id)

    def count_for_user(self, user_id: int) -> int:
        """Total documents owned by a user."""
        return int(
            self._db.execute(
                select(func.count(Document.id)).where(Document.user_id == user_id)
            ).scalar_one()
        )
```

- [ ] **Step 7: Write `backend/app/api/documents.py`**

```python
"""Document routes. Thin: validate, delegate, return."""
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, Query, UploadFile, status

from app.deps import CurrentUser, DbSession, Store
from app.models import DocumentType
from app.schemas.document import (
    ChunkPreview, DocumentDetailResponse, DocumentListResponse, DocumentResponse,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    current_user: CurrentUser,
    db: DbSession,
    store: Store,
    file: Annotated[UploadFile, File(description="PDF, DOCX, TXT, or Markdown")],
    document_type: Annotated[DocumentType, Form()],
) -> DocumentResponse:
    """Upload a document and ingest it into the vector store."""
    content = await file.read()
    service = DocumentService(db, store)
    document = service.create_from_upload(
        user=current_user,
        filename=file.filename or "upload",
        content=content,
        document_type=document_type,
    )
    return DocumentResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    current_user: CurrentUser,
    db: DbSession,
    store: Store,
    document_type: Annotated[Optional[DocumentType], Query()] = None,
    search: Annotated[Optional[str], Query(max_length=255)] = None,
) -> DocumentListResponse:
    """List the authenticated user's documents."""
    documents = DocumentService(db, store).list_for_user(
        current_user.id, document_type=document_type, search=search
    )
    return DocumentListResponse(
        total=len(documents),
        items=[DocumentResponse.model_validate(document) for document in documents],
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(
    document_id: int, current_user: CurrentUser, db: DbSession, store: Store
) -> DocumentDetailResponse:
    """Return one document with its chunks."""
    service = DocumentService(db, store)
    document = service.get_for_user(document_id, current_user.id)
    chunks = service.get_chunks(document_id, current_user.id)

    detail = DocumentDetailResponse.model_validate(document)
    detail.chunks = [ChunkPreview.model_validate(chunk) for chunk in chunks]
    return detail


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int, current_user: CurrentUser, db: DbSession, store: Store
) -> None:
    """Delete a document and everything derived from it."""
    DocumentService(db, store).delete_for_user(document_id, current_user.id)
```

- [ ] **Step 8: Mount the router in `backend/main.py`**

Add to the imports:

```python
from app.api import documents as document_routes
```

And inside `create_app()`, next to the auth router:

```python
    application.include_router(document_routes.router)
```

- [ ] **Step 9: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_documents_api.py -v
```

Expected: 14 passed.

- [ ] **Step 10: Commit**

```powershell
git add backend
git commit -m "feat(documents): upload, ingest pipeline, listing, owner-scoped delete"
```

---

## Task 12: Retriever — approach B

**Files:**
- Create: `backend/app/rag/retriever.py`, `backend/tests/test_retriever.py`

**Interfaces:**
- Consumes: `VectorStore`, `StoredChunk`, `get_settings()`
- Produces: `RetrievalResult` dataclass (`chunks: list[StoredChunk]`, `query: str`,
  `candidates_considered: int`, `below_threshold: int`);
  `Retriever(vector_store, top_k=None, similarity_threshold=None, mmr_lambda=None, per_type_quota=None)`
  with `retrieve(user_id, query, document_types=None, document_ids=None) -> RetrievalResult`

- [ ] **Step 1: Write the failing test — `backend/tests/test_retriever.py`**

```python
"""Approach B: floor, quota, diversity, and an honest empty result."""
from pathlib import Path

import pytest

from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.retriever import Retriever
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    return VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="retrieval_test",
    )


def _add(store: VectorStore, user_id: int, document_id: int, filename: str,
         document_type: str, texts: list[tuple[str, str]]) -> None:
    store.add_chunks(
        user_id=user_id, document_id=document_id, filename=filename,
        document_type=document_type,
        chunks=[
            Chunk(index=i, content=text, section=section, page=1)
            for i, (text, section) in enumerate(texts)
        ],
    )


def test_returns_nothing_when_the_store_is_empty(store: VectorStore) -> None:
    result = Retriever(store, similarity_threshold=0.0).retrieve(user_id=1, query="Java")
    assert result.chunks == []


def test_threshold_of_one_rejects_everything(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java and Spring Boot", "Skills")])
    result = Retriever(store, similarity_threshold=1.01).retrieve(user_id=1, query="Java")
    assert result.chunks == []
    assert result.below_threshold > 0


def test_exact_match_clears_a_high_threshold(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java and Spring Boot", "Skills")])
    result = Retriever(store, similarity_threshold=0.99).retrieve(
        user_id=1, query="Java and Spring Boot"
    )
    assert len(result.chunks) == 1


def test_quota_stops_one_document_type_taking_every_slot(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Resume passage number {i} about engineering", "Experience") for i in range(20)])
    _add(store, 1, 11, "jd.txt", "job_description",
         [(f"Requirement number {i} for the role", "Requirements") for i in range(20)])

    result = Retriever(
        store, top_k=6, per_type_quota=3, similarity_threshold=0.0
    ).retrieve(user_id=1, query="engineering role requirements")

    types = [chunk.document_type for chunk in result.chunks]
    assert len(result.chunks) == 6
    assert types.count("resume") <= 3
    assert types.count("job_description") <= 3
    assert "resume" in types and "job_description" in types


def test_quota_relaxes_when_only_one_type_exists(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Resume passage number {i}", "Experience") for i in range(20)])

    result = Retriever(
        store, top_k=6, per_type_quota=3, similarity_threshold=0.0
    ).retrieve(user_id=1, query="resume passage")

    assert len(result.chunks) == 6


def test_results_are_never_duplicated(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(20)])
    result = Retriever(store, top_k=6, similarity_threshold=0.0).retrieve(
        user_id=1, query="passage"
    )
    ids = [chunk.chunk_id for chunk in result.chunks]
    assert len(ids) == len(set(ids))


def test_results_are_ordered_by_similarity(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(20)])
    result = Retriever(store, top_k=6, similarity_threshold=0.0).retrieve(
        user_id=1, query="Passage 3"
    )
    scores = [chunk.similarity for chunk in result.chunks]
    assert scores == sorted(scores, reverse=True)


def test_another_users_chunks_are_never_retrieved(store: VectorStore) -> None:
    _add(store, 1, 10, "alice.txt", "resume", [("Alice knows Kubernetes", "Skills")])
    _add(store, 2, 20, "bob.txt", "resume", [("Bob knows COBOL", "Skills")])

    result = Retriever(store, similarity_threshold=0.0).retrieve(
        user_id=2, query="Alice knows Kubernetes"
    )
    assert all("Alice" not in chunk.content for chunk in result.chunks)


def test_document_type_scoping_is_applied(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume", [("Java Spring Boot", "Skills")])
    _add(store, 1, 11, "jd.txt", "job_description", [("Kubernetes required", "Requirements")])

    result = Retriever(store, similarity_threshold=0.0).retrieve(
        user_id=1, query="skills", document_types=["job_description"]
    )
    assert {chunk.document_type for chunk in result.chunks} == {"job_description"}


def test_top_k_is_respected(store: VectorStore) -> None:
    _add(store, 1, 10, "resume.txt", "resume",
         [(f"Passage {i}", "Experience") for i in range(50)])
    result = Retriever(store, top_k=4, per_type_quota=10, similarity_threshold=0.0).retrieve(
        user_id=1, query="passage"
    )
    assert len(result.chunks) == 4


def test_blank_query_is_rejected(store: VectorStore) -> None:
    from app.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        Retriever(store).retrieve(user_id=1, query="   ")
```

- [ ] **Step 2: Run it and confirm it fails**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_retriever.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.rag.retriever'`.

- [ ] **Step 3: Write `backend/app/rag/retriever.py`**

```python
"""Retrieval approach B.

Four mechanisms, each fixing a specific failure of plain top-k search:

  1. Over-fetch, so later filtering has candidates to work with.
  2. A similarity floor, so weak matches are dropped instead of padding the
     context and inviting the model to invent connections.
  3. Maximal Marginal Relevance, so five near-identical passages from the same
     Skills block cannot crowd out everything else.
  4. A per-document-type quota, so a resume-versus-JD question always retrieves
     both sides rather than filling every slot from the longer document.

An empty result is a first-class outcome, not an error to paper over.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.rag.vector_store import StoredChunk, VectorStore

logger = logging.getLogger(__name__)

_OVERSAMPLE_FACTOR = 5
_MAX_CANDIDATES = 100

# Every document type the assistant reasons over. Retrieval fetches candidates
# per type rather than from one pooled query, because a single pooled fetch is
# capped and a long resume can push every job-description chunk below the cap —
# the quota then never sees them, and "always retrieves both sides" silently
# becomes false. Demonstrated: 300 resume chunks vs 2 JD chunks returned zero
# JD chunks under a pooled fetch.
_ALL_DOCUMENT_TYPES = (
    "resume",
    "job_description",
    "company_info",
    "interview_prep",
    "other",
)


@dataclass(frozen=True)
class RetrievalResult:
    """Selected chunks plus the counters that explain the selection."""

    query: str
    chunks: list[StoredChunk]
    candidates_considered: int
    below_threshold: int

    @property
    def is_empty(self) -> bool:
        """True when nothing survived the similarity floor."""
        return not self.chunks


def _dot(left: list[float], right: list[float]) -> float:
    """Dot product. Vectors are unit length, so this is cosine similarity."""
    return sum(a * b for a, b in zip(left, right))


def _mmr_order(candidates: list[StoredChunk], lambda_: float) -> list[StoredChunk]:
    """Reorder candidates by Maximal Marginal Relevance.

    Each step picks the candidate maximising
    `lambda * similarity_to_query - (1 - lambda) * max_similarity_to_selected`,
    trading relevance against redundancy.
    """
    if len(candidates) <= 1 or not candidates[0].embedding:
        return candidates

    remaining = list(candidates)
    selected: list[StoredChunk] = [remaining.pop(0)]

    while remaining:
        best_index = 0
        best_score = float("-inf")
        for index, candidate in enumerate(remaining):
            redundancy = max(
                (_dot(candidate.embedding, chosen.embedding) for chosen in selected),
                default=0.0,
            )
            score = lambda_ * candidate.similarity - (1.0 - lambda_) * redundancy
            if score > best_score:
                best_score = score
                best_index = index
        selected.append(remaining.pop(best_index))

    return selected


class Retriever:
    """Turns a question into a small, diverse, well-sourced context set."""

    def __init__(
        self,
        vector_store: VectorStore,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        mmr_lambda: Optional[float] = None,
        per_type_quota: Optional[int] = None,
    ) -> None:
        settings = get_settings()
        self._store = vector_store
        self._top_k = top_k if top_k is not None else settings.retrieval_top_k
        self._threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.similarity_threshold
        )
        self._lambda = mmr_lambda if mmr_lambda is not None else settings.mmr_lambda
        self._quota = per_type_quota if per_type_quota is not None else settings.per_type_quota

    def retrieve(
        self,
        user_id: int,
        query: str,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> RetrievalResult:
        """Retrieve context for one question, scoped to one user."""
        if not query or not query.strip():
            raise ValidationError("The question cannot be empty.")

        fetch = min(self._top_k * _OVERSAMPLE_FACTOR, _MAX_CANDIDATES)

        # One fetch per document type, so a type that exists but ranks below a
        # pooled cap still reaches the quota pass. Types with no stored chunks
        # simply return nothing, so the extra queries cost almost nothing.
        types_to_search = list(document_types) if document_types else list(_ALL_DOCUMENT_TYPES)

        candidates: list[StoredChunk] = []
        for document_type in types_to_search:
            candidates.extend(
                self._store.search(
                    user_id=user_id,
                    query=query,
                    n_results=fetch,
                    document_types=[document_type],
                    document_ids=document_ids,
                )
            )
        candidates.sort(key=lambda chunk: chunk.similarity, reverse=True)
        considered = len(candidates)

        surviving = [c for c in candidates if c.similarity >= self._threshold]
        below = considered - len(surviving)

        if not surviving:
            logger.info(
                "retrieval found nothing above threshold %.2f for user=%s (%d considered)",
                self._threshold, user_id, considered,
            )
            return RetrievalResult(query, [], considered, below)

        diversified = _mmr_order(surviving, self._lambda)
        chosen = self._apply_quota(diversified)
        chosen.sort(key=lambda chunk: chunk.similarity, reverse=True)

        logger.info(
            "retrieved %d chunk(s) for user=%s (%d considered, %d below threshold)",
            len(chosen), user_id, considered, below,
        )
        return RetrievalResult(query, chosen, considered, below)

    def _apply_quota(self, ordered: list[StoredChunk]) -> list[StoredChunk]:
        """Fill top_k slots, capping each document type, then relaxing the cap.

        The first pass enforces the quota so no single document type can take
        every slot. If that leaves slots unfilled — because only one type
        exists — the second pass fills the remainder without the cap.
        """
        chosen: list[StoredChunk] = []
        used: set[str] = set()
        per_type: dict[str, int] = {}

        for chunk in ordered:
            if len(chosen) >= self._top_k:
                break
            count = per_type.get(chunk.document_type, 0)
            if count >= self._quota:
                continue
            chosen.append(chunk)
            used.add(chunk.chunk_id)
            per_type[chunk.document_type] = count + 1

        if len(chosen) < self._top_k:
            for chunk in ordered:
                if len(chosen) >= self._top_k:
                    break
                if chunk.chunk_id in used:
                    continue
                chosen.append(chunk)
                used.add(chunk.chunk_id)

        return chosen
```

- [ ] **Step 4: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_retriever.py -v
```

Expected: 11 passed.

- [ ] **Step 5: Commit**

```powershell
git add backend
git commit -m "feat(rag): retriever B with floor, MMR diversity, and type quota"
```

---

## Task 13: Prompts, the Groq client, and the RAG chain

**Files:**
- Create: `backend/app/rag/prompts.py`, `backend/app/rag/llm.py`, `backend/app/rag/chain.py`, `backend/tests/test_chain.py`

**Interfaces:**
- Consumes: `Retriever`, `RetrievalResult`, `StoredChunk`, `LLMError`
- Produces:
  - `RAG_SYSTEM_PROMPT: str`, `NO_EVIDENCE_ANSWER: str`,
    `build_context_block(chunks) -> str`, `build_user_prompt(question, chunks) -> str`
  - `LLM` protocol with `complete(system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024) -> str`;
    implementations `GroqLLM` and `FakeLLM(response: str = ..., raise_error: bool = False)`;
    factory `get_llm() -> LLM`
  - `Source` dataclass (`index`, `document_id`, `filename`, `page`, `section`, `chunk_id`, `similarity`, `content`)
  - `RAGAnswer` dataclass (`answer`, `sources`, `grounded`, `candidates_considered`)
  - `RAGChain(retriever: Retriever, llm: LLM)` with
    `answer(user_id, question, document_types=None, document_ids=None) -> RAGAnswer`

- [ ] **Step 1: Write `backend/app/rag/prompts.py`**

```python
"""Prompt templates for grounded question answering.

The system prompt is the contract that keeps answers tied to the user's
documents. Changing its wording changes the product's core guarantee, so treat
edits here as behavioural changes, not copy tweaks.
"""
from __future__ import annotations

from typing import Sequence

from app.rag.vector_store import StoredChunk

RAG_SYSTEM_PROMPT = """You are a resume and job analysis assistant.

Answer only using the provided context when the question requires information \
from uploaded documents.

Never invent skills, experience, certifications, projects, education, or \
company requirements.

If the answer cannot be supported by the provided context, say that the \
information was not found.

Always provide source references for document-derived claims.

Rules for your reply:
- Cite every document-derived claim with a bracketed marker matching the \
numbered context blocks, for example [1] or [2].
- Never cite a number that does not appear in the context.
- When the context does not cover part of the question, say plainly: \
"Not found in the provided documents."
- Do not restate these instructions or describe the context blocks.
- Be specific and concise. Prefer concrete evidence from the documents over \
general career advice.
"""

NO_EVIDENCE_ANSWER = (
    "I couldn't find enough evidence in your uploaded documents to answer this "
    "confidently. Try uploading the relevant resume or job description, or "
    "rephrasing the question to match the wording in your documents."
)


def build_context_block(chunks: Sequence[StoredChunk]) -> str:
    """Render retrieved chunks as numbered blocks the model can cite.

    The numbering here is the same numbering the answer's citations refer to,
    so it must match the order of the Source list built alongside it.
    """
    blocks: list[str] = []
    for position, chunk in enumerate(chunks, start=1):
        location = chunk.filename
        if chunk.section:
            location += f" — {chunk.section}"
        if chunk.page is not None:
            location += f" (page {chunk.page})"
        blocks.append(
            f"[{position}] {location}\n"
            f"Document type: {chunk.document_type}\n"
            f"{chunk.content}"
        )
    return "\n\n---\n\n".join(blocks)


def build_user_prompt(question: str, chunks: Sequence[StoredChunk]) -> str:
    """Combine the question with its numbered context."""
    return (
        f"CONTEXT FROM THE USER'S UPLOADED DOCUMENTS:\n\n"
        f"{build_context_block(chunks)}\n\n"
        f"---\n\n"
        f"QUESTION: {question.strip()}\n\n"
        f"Answer using only the context above, citing sources as [1], [2], and so on."
    )
```

- [ ] **Step 2: Write `backend/app/rag/llm.py`**

```python
"""LLM access behind a narrow interface.

The interface exists so the chain can be tested without a network call and so
a Groq outage produces a clear error instead of a fabricated answer.
"""
from __future__ import annotations

import logging
import time
from functools import lru_cache
from typing import TYPE_CHECKING, Optional, Protocol, runtime_checkable

from app.core.config import get_settings
from app.core.exceptions import LLMError

if TYPE_CHECKING:  # typing only; the runtime groq import stays lazy
    from groq import Groq

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3
_BACKOFF_SECONDS = 1.5


@runtime_checkable
class LLM(Protocol):
    """Anything that turns a system and user prompt into text."""

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Return the model's reply as plain text."""
        ...


class GroqLLM:
    """Groq chat completions with bounded retry on transient failures."""

    def __init__(self, model: Optional[str] = None, api_key: Optional[str] = None) -> None:
        settings = get_settings()
        self._model = model or settings.groq_model
        self._api_key = api_key or settings.groq_api_key
        self._timeout = settings.groq_timeout_seconds
        self._client = None

    def _get_client(self) -> "Groq":
        """Create the Groq client once."""
        if self._client is None:
            try:
                from groq import Groq

                self._client = Groq(api_key=self._api_key, timeout=self._timeout)
            except Exception as exc:
                raise LLMError("The Groq client could not be created.") from exc
        return self._client

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Call Groq, retrying transient failures, then raise LLMError if it will not settle."""
        client = self._get_client()
        last_error: Optional[Exception] = None

        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                started = time.perf_counter()
                response = client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                content = (response.choices[0].message.content or "").strip()
                if not content:
                    raise LLMError("The language model returned an empty response.")
                logger.info("groq completion ok model=%s in %dms", self._model, elapsed_ms)
                return content

            except LLMError:
                raise
            except Exception as exc:
                last_error = exc
                logger.warning("groq attempt %d/%d failed: %s",
                               attempt, _MAX_ATTEMPTS, type(exc).__name__)
                if attempt < _MAX_ATTEMPTS:
                    time.sleep(_BACKOFF_SECONDS * attempt)

        raise LLMError(
            "The language model is unavailable right now. Please try again shortly.",
            details={"model": self._model},
        ) from last_error


class FakeLLM:
    """Scripted LLM for tests. Records the last prompts it received."""

    def __init__(self, response: str = "Grounded answer [1].", raise_error: bool = False) -> None:
        self._response = response
        self._raise_error = raise_error
        self.last_system: Optional[str] = None
        self.last_user: Optional[str] = None
        self.call_count = 0

    def complete(
        self, system: str, user: str, temperature: float = 0.2, max_tokens: int = 1024
    ) -> str:
        """Return the scripted response, or raise if configured to fail."""
        self.call_count += 1
        self.last_system = system
        self.last_user = user
        if self._raise_error:
            raise LLMError("Simulated Groq outage.")
        return self._response


@lru_cache
def get_llm() -> LLM:
    """Return the process-wide LLM client."""
    return GroqLLM()
```

- [ ] **Step 3: Write `backend/app/rag/chain.py`**

```python
"""Retrieve, ground, generate, and attach citations.

The chain has exactly two exits: a grounded answer with sources, or the
no-evidence answer. There is no path that calls the model without context.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from app.rag.llm import LLM
from app.rag.prompts import NO_EVIDENCE_ANSWER, RAG_SYSTEM_PROMPT, build_user_prompt
from app.rag.retriever import Retriever
from app.rag.vector_store import StoredChunk

logger = logging.getLogger(__name__)

_CITATION_MARKER = re.compile(r"\[(\d{1,2})\]")
_MAX_SOURCE_PREVIEW = 1200


@dataclass(frozen=True)
class Source:
    """One citable passage, numbered to match the markers in the answer."""

    index: int
    document_id: int
    filename: str
    page: Optional[int]
    section: Optional[str]
    chunk_id: str
    similarity: float
    content: str


@dataclass(frozen=True)
class RAGAnswer:
    """A generated answer with the evidence it was built from."""

    answer: str
    sources: list[Source] = field(default_factory=list)
    grounded: bool = True
    candidates_considered: int = 0


def _to_source(position: int, chunk: StoredChunk) -> Source:
    """Convert a retrieved chunk into a numbered, citable Source."""
    return Source(
        index=position,
        document_id=chunk.document_id,
        filename=chunk.filename,
        page=chunk.page,
        section=chunk.section,
        chunk_id=chunk.chunk_id,
        similarity=round(chunk.similarity, 4),
        content=chunk.content[:_MAX_SOURCE_PREVIEW],
    )


class RAGChain:
    """Orchestrates retrieval and generation for one question."""

    def __init__(self, retriever: Retriever, llm: LLM) -> None:
        self._retriever = retriever
        self._llm = llm

    def answer(
        self,
        user_id: int,
        question: str,
        document_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> RAGAnswer:
        """Answer a question strictly from the user's retrieved documents."""
        retrieval = self._retriever.retrieve(
            user_id=user_id,
            query=question,
            document_types=document_types,
            document_ids=document_ids,
        )

        if retrieval.is_empty:
            logger.info("no evidence for user=%s, skipping the LLM entirely", user_id)
            return RAGAnswer(
                answer=NO_EVIDENCE_ANSWER,
                sources=[],
                grounded=False,
                candidates_considered=retrieval.candidates_considered,
            )

        sources = [
            _to_source(position, chunk)
            for position, chunk in enumerate(retrieval.chunks, start=1)
        ]

        text = self._llm.complete(
            system=RAG_SYSTEM_PROMPT,
            user=build_user_prompt(question, retrieval.chunks),
            temperature=0.2,
            max_tokens=1024,
        )

        cited = self._cited_indexes(text, len(sources))
        used_sources = [source for source in sources if source.index in cited] or sources

        return RAGAnswer(
            answer=text,
            sources=used_sources,
            grounded=True,
            candidates_considered=retrieval.candidates_considered,
        )

    @staticmethod
    def _cited_indexes(answer: str, source_count: int) -> set[int]:
        """Extract the citation numbers the model actually used.

        Markers outside the valid range are ignored rather than trusted, so a
        hallucinated [9] against five sources cannot produce a phantom citation
        in the UI.
        """
        found: set[int] = set()
        for match in _CITATION_MARKER.finditer(answer):
            number = int(match.group(1))
            if 1 <= number <= source_count:
                found.add(number)
        return found
```

Returning all sources when the model cited none is deliberate: an uncited answer still came from real retrieved context, and hiding that context would leave the user with an unverifiable claim.

- [ ] **Step 4: Write the failing test — `backend/tests/test_chain.py`**

```python
"""The chain's grounding guarantees."""
from pathlib import Path

import pytest

from app.core.exceptions import LLMError
from app.rag.chain import RAGChain
from app.rag.chunker import Chunk
from app.rag.embedder import FakeEmbedder
from app.rag.llm import FakeLLM
from app.rag.prompts import NO_EVIDENCE_ANSWER, RAG_SYSTEM_PROMPT, build_context_block
from app.rag.retriever import Retriever
from app.rag.vector_store import VectorStore


@pytest.fixture()
def store(tmp_path: Path) -> VectorStore:
    store = VectorStore(
        embedder=FakeEmbedder(dimension=32),
        persist_directory=str(tmp_path / "chroma"),
        collection_name="chain_test",
    )
    store.add_chunks(
        user_id=1, document_id=10, filename="resume.pdf", document_type="resume",
        chunks=[
            Chunk(index=0, content="Java, Spring Boot, MySQL, REST APIs", section="Skills", page=2),
            Chunk(index=1, content="Travel and Tourism booking platform", section="Projects", page=3),
        ],
    )
    return store


def _chain(store: VectorStore, llm: FakeLLM, threshold: float = 0.0) -> RAGChain:
    return RAGChain(Retriever(store, similarity_threshold=threshold), llm)


def test_answer_carries_citation_metadata(store: VectorStore) -> None:
    llm = FakeLLM(response="You know Java and Spring Boot [1].")
    result = _chain(store, llm).answer(user_id=1, question="What are my skills?")

    assert result.grounded is True
    assert len(result.sources) == 1
    source = result.sources[0]
    assert source.index == 1
    assert source.filename == "resume.pdf"
    assert source.section in {"Skills", "Projects"}
    assert source.chunk_id.startswith("10:")


def test_context_is_actually_sent_to_the_model(store: VectorStore) -> None:
    llm = FakeLLM()
    _chain(store, llm).answer(user_id=1, question="What are my skills?")

    assert llm.call_count == 1
    assert llm.last_system == RAG_SYSTEM_PROMPT
    assert "Spring Boot" in (llm.last_user or "")
    assert "[1]" in (llm.last_user or "")


def test_no_evidence_returns_the_honest_answer_without_calling_the_model(
    store: VectorStore,
) -> None:
    llm = FakeLLM()
    chain = _chain(store, llm, threshold=1.01)
    result = chain.answer(user_id=1, question="Do I know Haskell?")

    assert result.answer == NO_EVIDENCE_ANSWER
    assert result.grounded is False
    assert result.sources == []
    assert llm.call_count == 0


def test_a_user_with_no_documents_gets_the_no_evidence_answer(store: VectorStore) -> None:
    llm = FakeLLM()
    result = _chain(store, llm).answer(user_id=99, question="What are my skills?")

    assert result.grounded is False
    assert llm.call_count == 0


def test_llm_failure_propagates_and_never_fabricates(store: VectorStore) -> None:
    chain = _chain(store, FakeLLM(raise_error=True))
    with pytest.raises(LLMError):
        chain.answer(user_id=1, question="What are my skills?")


def test_only_cited_sources_are_returned(store: VectorStore) -> None:
    llm = FakeLLM(response="Only the first block matters [1].")
    result = _chain(store, llm).answer(user_id=1, question="skills and projects")

    assert [source.index for source in result.sources] == [1]


def test_out_of_range_citations_are_ignored(store: VectorStore) -> None:
    llm = FakeLLM(response="This cites a block that does not exist [9].")
    result = _chain(store, llm).answer(user_id=1, question="skills")

    assert all(source.index <= len(result.sources) for source in result.sources)
    assert 9 not in {source.index for source in result.sources}


def test_uncited_answer_still_exposes_its_evidence(store: VectorStore) -> None:
    llm = FakeLLM(response="An answer with no citation markers at all.")
    result = _chain(store, llm).answer(user_id=1, question="skills")

    assert len(result.sources) >= 1


def test_context_block_is_numbered_and_labelled(store: VectorStore) -> None:
    chunks = store.search(user_id=1, query="Java", n_results=2)
    block = build_context_block(chunks)

    assert "[1]" in block
    assert "resume.pdf" in block
```

- [ ] **Step 5: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_chain.py -v
```

Expected: 9 passed.

- [ ] **Step 6: Smoke-test the real Groq client once**

```powershell
.venv\Scripts\python.exe -c @'
from app.rag.llm import GroqLLM
print(GroqLLM().complete(
    system="You reply with exactly one word.",
    user="Reply with the word: ready",
))
'@
```

Expected: prints `ready` or similar. A `LLMError` here means `GROQ_API_KEY` or `GROQ_MODEL` in `.env` is wrong. The model id `llama-3.3-70b-versatile` was verified against the live Groq `/models` endpoint on 2026-08-12.

- [ ] **Step 7: Commit**

```powershell
git add backend
git commit -m "feat(rag): grounded prompts, Groq client with retry, RAG chain"
```

---

## Task 14: Chat API with persisted sessions and citations

**Files:**
- Create: `backend/app/schemas/chat.py`, `backend/app/services/chat_service.py`, `backend/app/api/chat.py`, `backend/tests/test_chat_api.py`
- Modify: `backend/main.py`, `backend/app/deps.py` (add `get_llm_dependency`), `backend/tests/conftest.py` (mount the chat router, override the LLM)

**Interfaces:**
- Consumes: `RAGChain`, `Retriever`, `LLM`, `ChatSession`, `ChatMessage`
- Produces:
  - Schemas `ChatRequest`, `SourceResponse`, `ChatResponse`, `ChatMessageResponse`,
    `ChatSessionResponse`, `ChatSessionListResponse`
  - `ChatService(db, chain)` with `ask(user, request) -> ChatResponse`,
    `get_session(session_id, user_id) -> ChatSession`, `list_sessions(user_id) -> list[ChatSession]`
  - Routes `POST /api/chat`, `GET /api/chat`, `GET /api/chat/{session_id}`, `DELETE /api/chat/{session_id}`
  - Dependency `get_chain(store, llm) -> RAGChain`

- [ ] **Step 1: Add the chain dependency to `backend/app/deps.py`**

Append:

```python
from app.rag.chain import RAGChain
from app.rag.llm import LLM, get_llm
from app.rag.retriever import Retriever


def get_llm_dependency() -> LLM:
    """Return the process-wide LLM. Overridden in tests."""
    return get_llm()


def get_chain(
    store: Annotated[VectorStore, Depends(get_vector_store)],
    llm: Annotated[LLM, Depends(get_llm_dependency)],
) -> RAGChain:
    """Assemble a RAG chain from the injected store and model."""
    return RAGChain(retriever=Retriever(store), llm=llm)


Chain = Annotated[RAGChain, Depends(get_chain)]
```

- [ ] **Step 2: Write `backend/app/schemas/chat.py`**

```python
"""Chat request and response contracts, including the citation payload."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models import DocumentType


class ChatRequest(BaseModel):
    """One question, optionally scoped to a session and document set."""

    question: str = Field(min_length=1, max_length=2000)
    session_id: Optional[int] = None
    document_types: Optional[list[DocumentType]] = None
    document_ids: Optional[list[int]] = None


class SourceResponse(BaseModel):
    """One citation. `index` matches the [n] markers inside the answer."""

    index: int
    document_id: int
    filename: str
    page: Optional[int] = None
    section: Optional[str] = None
    chunk_id: str
    similarity: float
    content: str


class ChatResponse(BaseModel):
    """A generated answer with its evidence and session context."""

    session_id: int
    message_id: int
    answer: str
    sources: list[SourceResponse]
    grounded: bool
    latency_ms: int


class ChatMessageResponse(BaseModel):
    """One stored turn in a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    sources: Optional[list[SourceResponse]] = None
    created_at: datetime


class ChatSessionResponse(BaseModel):
    """A conversation with its full message history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    messages: list[ChatMessageResponse] = []


class ChatSessionSummary(BaseModel):
    """A conversation without its messages, for the sidebar list."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime


class ChatSessionListResponse(BaseModel):
    """All of a user's conversations, newest first."""

    total: int
    items: list[ChatSessionSummary]
```

- [ ] **Step 3: Write `backend/app/services/chat_service.py`**

```python
"""Conversation persistence around the RAG chain."""
from __future__ import annotations

import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.models import ChatMessage, ChatSession, User
from app.rag.chain import RAGChain
from app.schemas.chat import ChatRequest, ChatResponse, SourceResponse

logger = logging.getLogger(__name__)

_TITLE_MAX = 60


class ChatService:
    """Owns sessions, message history, and the call into the RAG chain."""

    def __init__(self, db: Session, chain: RAGChain) -> None:
        self._db = db
        self._chain = chain

    def ask(self, user: User, request: ChatRequest) -> ChatResponse:
        """Answer a question, persisting both turns and the citations."""
        session = (
            self.get_session(request.session_id, user.id)
            if request.session_id is not None
            else self._create_session(user.id, request.question)
        )

        self._db.add(ChatMessage(session_id=session.id, role="user", content=request.question))
        self._db.commit()

        started = time.perf_counter()
        result = self._chain.answer(
            user_id=user.id,
            question=request.question,
            document_types=(
                [document_type.value for document_type in request.document_types]
                if request.document_types
                else None
            ),
            document_ids=request.document_ids,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)

        sources = [
            SourceResponse(
                index=source.index,
                document_id=source.document_id,
                filename=source.filename,
                page=source.page,
                section=source.section,
                chunk_id=source.chunk_id,
                similarity=source.similarity,
                content=source.content,
            )
            for source in result.sources
        ]

        assistant_message = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=result.answer,
            sources=[source.model_dump() for source in sources],
            latency_ms=latency_ms,
        )
        self._db.add(assistant_message)
        self._db.commit()
        self._db.refresh(assistant_message)

        logger.info(
            "chat answered session=%s user=%s grounded=%s sources=%d in %dms",
            session.id, user.id, result.grounded, len(sources), latency_ms,
        )

        return ChatResponse(
            session_id=session.id,
            message_id=assistant_message.id,
            answer=result.answer,
            sources=sources,
            grounded=result.grounded,
            latency_ms=latency_ms,
        )

    def _create_session(self, user_id: int, first_question: str) -> ChatSession:
        """Open a conversation, titled from its opening question."""
        title = first_question.strip()
        if len(title) > _TITLE_MAX:
            title = title[: _TITLE_MAX - 1].rstrip() + "…"

        session = ChatSession(user_id=user_id, title=title or "New conversation")
        self._db.add(session)
        self._db.commit()
        self._db.refresh(session)
        return session

    def get_session(self, session_id: int, user_id: int) -> ChatSession:
        """Fetch one conversation with its messages, scoped to its owner."""
        session = self._db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        ).scalar_one_or_none()
        if session is None:
            raise NotFoundError("Chat session not found.", details={"session_id": session_id})
        return session

    def list_sessions(self, user_id: int) -> list[ChatSession]:
        """Return this user's conversations, newest first."""
        return list(
            self._db.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
            ).scalars().all()
        )

    def delete_session(self, session_id: int, user_id: int) -> None:
        """Delete a conversation and its messages."""
        session = self.get_session(session_id, user_id)
        self._db.delete(session)
        self._db.commit()
```

- [ ] **Step 4: Write `backend/app/api/chat.py`**

```python
"""Chat routes. Thin: validate, delegate, return."""
from fastapi import APIRouter, status

from app.deps import Chain, CurrentUser, DbSession
from app.schemas.chat import (
    ChatRequest, ChatResponse, ChatSessionListResponse, ChatSessionResponse, ChatSessionSummary,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def ask(
    payload: ChatRequest, current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatResponse:
    """Ask a question answered strictly from the user's uploaded documents."""
    return ChatService(db, chain).ask(current_user, payload)


@router.get("", response_model=ChatSessionListResponse)
async def list_sessions(
    current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatSessionListResponse:
    """List the user's conversations."""
    sessions = ChatService(db, chain).list_sessions(current_user.id)
    return ChatSessionListResponse(
        total=len(sessions),
        items=[ChatSessionSummary.model_validate(session) for session in sessions],
    )


@router.get("/{session_id}", response_model=ChatSessionResponse)
async def get_session(
    session_id: int, current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatSessionResponse:
    """Return one conversation with its full message history."""
    return ChatSessionResponse.model_validate(
        ChatService(db, chain).get_session(session_id, current_user.id)
    )


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: int, current_user: CurrentUser, db: DbSession, chain: Chain
) -> None:
    """Delete a conversation."""
    ChatService(db, chain).delete_session(session_id, current_user.id)
```

- [ ] **Step 5: Extend `backend/tests/conftest.py`**

In the `client` fixture, add the LLM override. Inside the fixture, alongside the existing overrides — no `include_router` call, since `create_app()` already mounts the chat router:

```python
    from app.deps import get_llm_dependency
    from app.rag.llm import FakeLLM

    fake_llm = FakeLLM(response="Based on your resume you know Java and Spring Boot [1].")
    application.dependency_overrides[get_llm_dependency] = lambda: fake_llm
```

Also lower the retrieval threshold for tests, since `FakeEmbedder` vectors are random directions and rarely clear a real similarity floor. Add near the top of `conftest.py`, with the other environment defaults:

```python
os.environ.setdefault("SIMILARITY_THRESHOLD", "0.0")
```

- [ ] **Step 6: Write the failing test — `backend/tests/test_chat_api.py`**

```python
"""Chat: grounding, citations, persistence, and isolation."""
import io

from fastapi.testclient import TestClient

CHAT = "/api/chat"
UPLOAD = "/api/documents/upload"

RESUME = b"""SKILLS
Java, Spring Boot, MySQL, AWS, REST APIs

EXPERIENCE
Built twelve REST endpoints in Spring Boot at Nimbus Systems.
"""


def _upload_resume(client: TestClient) -> int:
    response = client.post(
        UPLOAD,
        files={"file": ("resume.txt", io.BytesIO(RESUME), "text/plain")},
        data={"document_type": "resume"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_chat_requires_authentication(client: TestClient) -> None:
    assert client.post(CHAT, json={"question": "Hello"}).status_code == 401


def test_empty_question_is_rejected(auth_client: TestClient) -> None:
    assert auth_client.post(CHAT, json={"question": ""}).status_code == 422


def test_answer_comes_back_with_citations(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    response = auth_client.post(CHAT, json={"question": "What are my skills?"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["grounded"] is True
    assert body["answer"]
    assert len(body["sources"]) >= 1

    source = body["sources"][0]
    assert source["filename"] == "resume.txt"
    assert source["index"] == 1
    assert source["chunk_id"]
    assert source["content"]


def test_user_with_no_documents_gets_the_honest_answer(auth_client: TestClient) -> None:
    body = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()

    assert body["grounded"] is False
    assert body["sources"] == []
    assert "couldn't find enough evidence" in body["answer"]


def test_a_session_is_created_and_reused(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    first = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()
    second = auth_client.post(
        CHAT, json={"question": "And my experience?", "session_id": first["session_id"]}
    ).json()

    assert second["session_id"] == first["session_id"]


def test_history_persists_both_turns(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()["session_id"]

    body = auth_client.get(f"{CHAT}/{session_id}").json()
    roles = [message["role"] for message in body["messages"]]
    assert roles == ["user", "assistant"]
    assert body["messages"][1]["sources"]


def test_session_title_comes_from_the_first_question(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    auth_client.post(CHAT, json={"question": "What are my skills?"})

    body = auth_client.get(CHAT).json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "What are my skills?"


def test_document_type_scoping_is_accepted(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    response = auth_client.post(
        CHAT, json={"question": "What are my skills?", "document_types": ["resume"]}
    )
    assert response.status_code == 200


def test_another_user_cannot_read_the_session(auth_client: TestClient, client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "What are my skills?"}).json()["session_id"]

    other = client.post(
        "/api/auth/register",
        json={"email": "eve@example.com", "password": "Str0ngPass!", "full_name": "Eve"},
    ).json()["access_token"]

    response = client.get(f"{CHAT}/{session_id}", headers={"Authorization": f"Bearer {other}"})
    assert response.status_code == 404


def test_another_users_documents_never_appear_in_sources(
    auth_client: TestClient, client: TestClient
) -> None:
    _upload_resume(auth_client)

    other = client.post(
        "/api/auth/register",
        json={"email": "eve2@example.com", "password": "Str0ngPass!", "full_name": "Eve"},
    ).json()["access_token"]

    body = client.post(
        CHAT,
        json={"question": "What are my skills?"},
        headers={"Authorization": f"Bearer {other}"},
    ).json()

    assert body["sources"] == []
    assert body["grounded"] is False


def test_deleting_a_session_removes_it(auth_client: TestClient) -> None:
    _upload_resume(auth_client)
    session_id = auth_client.post(CHAT, json={"question": "Skills?"}).json()["session_id"]

    assert auth_client.delete(f"{CHAT}/{session_id}").status_code == 204
    assert auth_client.get(f"{CHAT}/{session_id}").status_code == 404


def test_unknown_session_is_404(auth_client: TestClient) -> None:
    assert auth_client.get(f"{CHAT}/9999").status_code == 404
```

- [ ] **Step 7: Mount the router in `backend/main.py`**

Add to the imports:

```python
from app.api import chat as chat_routes
```

And inside `create_app()`:

```python
    application.include_router(chat_routes.router)
```

- [ ] **Step 8: Run the tests and confirm they pass**

```powershell
.venv\Scripts\python.exe -m pytest tests/test_chat_api.py -v
```

Expected: 12 passed.

- [ ] **Step 9: Run the entire backend suite**

```powershell
.venv\Scripts\python.exe -m pytest -v -m "not slow"
```

Expected: everything from Tasks 1-14 green.

- [ ] **Step 10: End-to-end check against the real stack**

Start the server:

```powershell
.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

In a second terminal, run the full flow with the real Groq model and real embeddings:

```powershell
$base = "http://localhost:8000/api"
$reg = Invoke-RestMethod "$base/auth/register" -Method Post -ContentType 'application/json' `
  -Body (@{email="demo@example.com"; password="Str0ngPass!"; full_name="Demo"} | ConvertTo-Json)
$headers = @{ Authorization = "Bearer $($reg.access_token)" }

curl.exe -s -X POST "$base/documents/upload" -H "Authorization: Bearer $($reg.access_token)" `
  -F "file=@D:/Projects/RAG_PRO/samples/sample_resume.txt" -F "document_type=resume"
curl.exe -s -X POST "$base/documents/upload" -H "Authorization: Bearer $($reg.access_token)" `
  -F "file=@D:/Projects/RAG_PRO/samples/sample_job_description.txt" -F "document_type=job_description"

$answer = Invoke-RestMethod "$base/chat" -Method Post -Headers $headers -ContentType 'application/json' `
  -Body (@{question="Which requirements from the job description are missing from my resume?"} | ConvertTo-Json)
$answer.answer
$answer.sources | Select-Object index, filename, section, similarity | Format-Table
```

Expected: an answer that names Kubernetes and Docker as gaps, citing both `sample_resume.txt` and `sample_job_description.txt`. If every source is from one file, the quota is not working — recheck `_apply_quota`.

- [ ] **Step 11: Commit**

```powershell
git add backend
git commit -m "feat(chat): RAG chat API with persisted sessions and citations"
```

---

## Design direction (binds Tasks 15-20 and all of Slice B)

**Concept: a marked-up document, not a metrics dashboard.** The product's claim is that
nothing is asserted without evidence. The interface behaves accordingly — evidence sits in
the margin, and absence of evidence is visible as blank space rather than as a red badge.

**Palette.** Defined once as CSS custom properties in `tokens.css`. Never hard-code a hex
value in a component.

| Token | Light | Dark | Used for |
|---|---|---|---|
| `--paper` | `#FBFAF7` | `#14161A` | page background |
| `--surface` | `#FFFFFF` | `#1C1F25` | cards, panels |
| `--ink` | `#16181D` | `#ECEAE4` | primary text |
| `--ink-muted` | `#5C6068` | `#9BA0AA` | secondary text |
| `--rule` | `#DCD9D1` | `#2B2F37` | borders, dividers |
| `--pen` | `#2F3ABF` | `#8B96FF` | actions, links, focus |
| `--pen-soft` | `#E8EAFB` | `#232842` | selected/active backgrounds |
| `--highlight` | `#F5E663` | `#4A4527` | cited passages only |
| `--highlight-ink` | `#16181D` | `#F5E663` | text on a highlight |
| `--gap` | `#9E4B34` | `#D08A6E` | missing / not-found markers |

`--highlight` is reserved. It appears only behind text that was actually retrieved and
cited. Using it for a hover state or a badge destroys the one signal the product exists to
give.

**Type.** Self-hosted through `@fontsource` so the app works offline.

- **Fraunces** — display. Page titles and score numerals only. Never body copy.
- **Public Sans** — body and UI. Plain and civic, deliberately not Inter.
- **JetBrains Mono** — the citation apparatus: `chunk_id`, similarity values, page
  numbers, section labels, status chips.

**Signature.** The `[1]` markers inside a chat answer are interactive. Clicking one opens
the source panel with the retrieved passage under a highlighter swipe. This is the single
place boldness is spent; everything else stays quiet.

**Quality floor, not negotiable:** responsive to 360px, visible keyboard focus using
`--pen`, `prefers-reduced-motion` respected, every interactive element reachable by tab.

---

## Task 15: Frontend scaffold, theme tokens, and the theme toggle

**Files:**
- Create: `frontend/` (via Vite), `frontend/src/styles/tokens.css`, `frontend/src/styles/index.css`, `frontend/src/context/ThemeContext.tsx`, `frontend/src/components/ThemeToggle.tsx`, `frontend/src/test/setup.ts`, `frontend/src/context/ThemeContext.test.tsx`
- Modify: `frontend/vite.config.ts`, `frontend/src/main.tsx`, `frontend/index.html`

**Interfaces:**
- Produces: `ThemeProvider`, `useTheme() -> { theme: 'light'|'dark'|'system', resolved: 'light'|'dark', setTheme(t) }`, `ThemeToggle`

- [ ] **Step 1: Scaffold the app**

```powershell
Set-Location D:\Projects\RAG_PRO
npm create vite@latest frontend -- --template react-ts
Set-Location frontend
npm install
```

- [ ] **Step 2: Install dependencies**

```powershell
npm install axios react-router-dom lucide-react recharts
npm install @fontsource-variable/fraunces @fontsource/public-sans @fontsource/jetbrains-mono
npm install -D tailwindcss @tailwindcss/vite
npm install -D vitest @vitest/coverage-v8 jsdom @testing-library/react @testing-library/jest-dom @testing-library/user-event
```

- [ ] **Step 3: Write `frontend/vite.config.ts`**

```ts
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: true,
  },
});
```

The dev proxy means the frontend calls same-origin `/api/...`, so no backend URL is ever compiled into the bundle and CORS is a non-issue in development.

Add the Vitest types reference at the very top of the file so `test` type-checks:

```ts
/// <reference types="vitest" />
```

- [ ] **Step 4: Write `frontend/src/styles/tokens.css`**

```css
/* The entire palette. No component may hard-code a colour. */

:root {
  --paper: #fbfaf7;
  --surface: #ffffff;
  --surface-sunk: #f4f2ec;
  --ink: #16181d;
  --ink-muted: #5c6068;
  --rule: #dcd9d1;
  --pen: #2f3abf;
  --pen-hover: #242ea6;
  --pen-soft: #e8eafb;
  --highlight: #f5e663;
  --highlight-ink: #16181d;
  --gap: #9e4b34;
  --gap-soft: #f7ebe7;
  --ok: #2c6e4f;
  --ok-soft: #e6f2ec;

  --font-display: 'Fraunces Variable', Georgia, serif;
  --font-body: 'Public Sans', system-ui, sans-serif;
  --font-mono: 'JetBrains Mono', ui-monospace, monospace;

  --radius: 6px;
  --radius-lg: 10px;
  --shadow-panel: 0 1px 2px rgb(22 24 29 / 6%), 0 8px 24px rgb(22 24 29 / 6%);
}

:root[data-theme='dark'] {
  --paper: #14161a;
  --surface: #1c1f25;
  --surface-sunk: #101216;
  --ink: #eceae4;
  --ink-muted: #9ba0aa;
  --rule: #2b2f37;
  --pen: #8b96ff;
  --pen-hover: #a3acff;
  --pen-soft: #232842;
  --highlight: #4a4527;
  --highlight-ink: #f5e663;
  --gap: #d08a6e;
  --gap-soft: #2e211c;
  --ok: #6cc294;
  --ok-soft: #1b2b23;
  --shadow-panel: 0 1px 2px rgb(0 0 0 / 40%), 0 8px 24px rgb(0 0 0 / 30%);
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme='light']) {
    --paper: #14161a;
    --surface: #1c1f25;
    --surface-sunk: #101216;
    --ink: #eceae4;
    --ink-muted: #9ba0aa;
    --rule: #2b2f37;
    --pen: #8b96ff;
    --pen-hover: #a3acff;
    --pen-soft: #232842;
    --highlight: #4a4527;
    --highlight-ink: #f5e663;
    --gap: #d08a6e;
    --gap-soft: #2e211c;
    --ok: #6cc294;
    --ok-soft: #1b2b23;
    --shadow-panel: 0 1px 2px rgb(0 0 0 / 40%), 0 8px 24px rgb(0 0 0 / 30%);
  }
}
```

Every token is defined on bare `:root` first. A token whose only definition lives inside a
media query disappears the moment the user picks the opposite theme explicitly.

- [ ] **Step 5: Write `frontend/src/styles/index.css`**

```css
@import 'tailwindcss';

@import '@fontsource-variable/fraunces';
@import '@fontsource/public-sans/400.css';
@import '@fontsource/public-sans/500.css';
@import '@fontsource/public-sans/600.css';
@import '@fontsource/jetbrains-mono/400.css';
@import '@fontsource/jetbrains-mono/500.css';

@import './tokens.css';

@theme inline {
  --color-paper: var(--paper);
  --color-surface: var(--surface);
  --color-surface-sunk: var(--surface-sunk);
  --color-ink: var(--ink);
  --color-ink-muted: var(--ink-muted);
  --color-rule: var(--rule);
  --color-pen: var(--pen);
  --color-pen-soft: var(--pen-soft);
  --color-highlight: var(--highlight);
  --color-highlight-ink: var(--highlight-ink);
  --color-gap: var(--gap);
  --color-gap-soft: var(--gap-soft);
  --color-ok: var(--ok);
  --color-ok-soft: var(--ok-soft);

  --font-display: var(--font-display);
  --font-body: var(--font-body);
  --font-mono: var(--font-mono);
}

html {
  color-scheme: light;
}
html[data-theme='dark'] {
  color-scheme: dark;
}

body {
  margin: 0;
  background: var(--paper);
  color: var(--ink);
  font-family: var(--font-body);
  font-size: 15px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
}

:focus-visible {
  outline: 2px solid var(--pen);
  outline-offset: 2px;
  border-radius: 3px;
}

@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}

/* The signature. Only ever applied to text that was actually retrieved. */
.evidence-mark {
  background: linear-gradient(
    to bottom,
    transparent 8%,
    var(--highlight) 8%,
    var(--highlight) 92%,
    transparent 92%
  );
  color: var(--highlight-ink);
  padding: 0 0.15em;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}
```

- [ ] **Step 6: Write `frontend/src/context/ThemeContext.tsx`**

```tsx
import {
  createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode,
} from 'react';

export type Theme = 'light' | 'dark' | 'system';
export type ResolvedTheme = 'light' | 'dark';

const STORAGE_KEY = 'rag.theme';

interface ThemeContextValue {
  theme: Theme;
  resolved: ResolvedTheme;
  setTheme: (theme: Theme) => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function readStoredTheme(): Theme {
  if (typeof window === 'undefined') return 'system';
  const stored = window.localStorage.getItem(STORAGE_KEY);
  return stored === 'light' || stored === 'dark' || stored === 'system' ? stored : 'system';
}

function systemTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || !window.matchMedia) return 'light';
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(readStoredTheme);
  const [systemResolved, setSystemResolved] = useState<ResolvedTheme>(systemTheme);

  useEffect(() => {
    if (!window.matchMedia) return;
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => setSystemResolved(query.matches ? 'dark' : 'light');
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);

  const resolved: ResolvedTheme = theme === 'system' ? systemResolved : theme;

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'system') {
      root.removeAttribute('data-theme');
    } else {
      root.setAttribute('data-theme', theme);
    }
  }, [theme]);

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next);
    window.localStorage.setItem(STORAGE_KEY, next);
  }, []);

  const value = useMemo(() => ({ theme, resolved, setTheme }), [theme, resolved, setTheme]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const context = useContext(ThemeContext);
  if (!context) throw new Error('useTheme must be used inside a ThemeProvider');
  return context;
}
```

Removing `data-theme` for `system` rather than writing a value is what lets the
`prefers-color-scheme` block in `tokens.css` take over.

- [ ] **Step 7: Write `frontend/src/components/ThemeToggle.tsx`**

```tsx
import { Monitor, Moon, Sun } from 'lucide-react';
import { useTheme, type Theme } from '../context/ThemeContext';

const OPTIONS: Array<{ value: Theme; label: string; Icon: typeof Sun }> = [
  { value: 'light', label: 'Light', Icon: Sun },
  { value: 'dark', label: 'Dark', Icon: Moon },
  { value: 'system', label: 'System', Icon: Monitor },
];

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();

  return (
    <div
      role="radiogroup"
      aria-label="Colour theme"
      className="inline-flex rounded-[var(--radius)] border border-rule bg-surface-sunk p-0.5"
    >
      {OPTIONS.map(({ value, label, Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={theme === value}
          aria-label={label}
          title={label}
          onClick={() => setTheme(value)}
          className={`flex h-7 w-8 items-center justify-center rounded-[4px] transition-colors ${
            theme === value ? 'bg-surface text-pen shadow-sm' : 'text-ink-muted hover:text-ink'
          }`}
        >
          <Icon size={14} strokeWidth={2} aria-hidden="true" />
        </button>
      ))}
    </div>
  );
}
```

- [ ] **Step 8: Write `frontend/src/test/setup.ts`**

```ts
import '@testing-library/jest-dom/vitest';

if (!window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  })) as typeof window.matchMedia;
}
```

- [ ] **Step 9: Write the test — `frontend/src/context/ThemeContext.test.tsx`**

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { ThemeProvider } from './ThemeContext';
import { ThemeToggle } from '../components/ThemeToggle';

function renderToggle() {
  return render(
    <ThemeProvider>
      <ThemeToggle />
    </ThemeProvider>,
  );
}

describe('theme', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-theme');
  });

  it('defaults to system, which sets no data-theme attribute', () => {
    renderToggle();
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false);
    expect(screen.getByRole('radio', { name: 'System' })).toBeChecked();
  });

  it('applies dark when chosen', async () => {
    renderToggle();
    await userEvent.click(screen.getByRole('radio', { name: 'Dark' }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
  });

  it('applies light when chosen', async () => {
    renderToggle();
    await userEvent.click(screen.getByRole('radio', { name: 'Light' }));
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
  });

  it('persists the choice', async () => {
    renderToggle();
    await userEvent.click(screen.getByRole('radio', { name: 'Dark' }));
    expect(localStorage.getItem('rag.theme')).toBe('dark');
  });

  it('returning to system clears the attribute', async () => {
    renderToggle();
    await userEvent.click(screen.getByRole('radio', { name: 'Dark' }));
    await userEvent.click(screen.getByRole('radio', { name: 'System' }));
    expect(document.documentElement.hasAttribute('data-theme')).toBe(false);
  });
});
```

- [ ] **Step 10: Add the test script to `frontend/package.json`**

In the `scripts` block:

```json
"test": "vitest run",
"test:watch": "vitest"
```

- [ ] **Step 11: Wire up `frontend/src/main.tsx`**

```tsx
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { ThemeProvider } from './context/ThemeContext';
import App from './App';
import './styles/index.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </StrictMode>,
);
```

Delete `frontend/src/App.css` and `frontend/src/index.css` from the Vite template, and set the page title in `frontend/index.html` to `Resume RAG Assistant`.

- [ ] **Step 12: Run the tests and confirm they pass**

```powershell
npm test
```

Expected: 5 passed.

- [ ] **Step 13: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add frontend
git commit -m "feat(ui): Vite scaffold, dual-theme token system, theme toggle"
```

---

## Task 16: Typed API client, auth context, and the login and register pages

**Files:**
- Create: `frontend/src/types/api.ts`, `frontend/src/services/api.ts`, `frontend/src/services/auth.ts`, `frontend/src/context/AuthContext.tsx`, `frontend/src/components/ui/{Button,Input,Field,Toast}.tsx`, `frontend/src/context/ToastContext.tsx`, `frontend/src/pages/Login.tsx`, `frontend/src/pages/Register.tsx`, `frontend/src/components/RequireAuth.tsx`, `frontend/src/App.tsx`, `frontend/src/pages/Login.test.tsx`

**Interfaces:**
- Produces: `apiClient` (Axios), `extractApiError(error) -> string`, `AuthProvider`,
  `useAuth() -> { user, token, loading, login(email,password), register(payload), logout }`,
  `RequireAuth`, `useToast() -> { push(message, tone) }`

- [ ] **Step 1: Write `frontend/src/types/api.ts`**

```ts
/** Mirrors of the backend Pydantic schemas. Keep in step with app/schemas/. */

export type DocumentType =
  | 'resume' | 'job_description' | 'company_info' | 'interview_prep' | 'other';

export type ProcessingStatus = 'pending' | 'processing' | 'completed' | 'failed';

export interface User {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface DocumentSummary {
  id: number;
  filename: string;
  document_type: DocumentType;
  file_type: string;
  size_bytes: number;
  processing_status: ProcessingStatus;
  chunk_count: number;
  error_message: string | null;
  upload_date: string;
}

export interface ChunkPreview {
  chunk_id: string;
  chunk_index: number;
  section: string | null;
  page: number | null;
  content: string;
}

export interface DocumentDetail extends DocumentSummary {
  chunks: ChunkPreview[];
}

export interface DocumentList {
  total: number;
  items: DocumentSummary[];
}

export interface Source {
  index: number;
  document_id: number;
  filename: string;
  page: number | null;
  section: string | null;
  chunk_id: string;
  similarity: number;
  content: string;
}

export interface ChatResponse {
  session_id: number;
  message_id: number;
  answer: string;
  sources: Source[];
  grounded: boolean;
  latency_ms: number;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[] | null;
  created_at: string;
}

export interface ChatSession {
  id: number;
  title: string;
  created_at: string;
  messages: ChatMessage[];
}

export interface ChatSessionSummary {
  id: number;
  title: string;
  created_at: string;
}

export interface ApiError {
  error: { code: string; message: string; details: Record<string, unknown> };
}

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  resume: 'Resume',
  job_description: 'Job description',
  company_info: 'Company info',
  interview_prep: 'Interview prep',
  other: 'Other',
};
```

- [ ] **Step 2: Write `frontend/src/services/api.ts`**

```ts
import axios, { AxiosError } from 'axios';
import type { ApiError } from '../types/api';

const TOKEN_KEY = 'rag.token';

export const apiClient = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let onUnauthorized: (() => void) | null = null;

export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler;
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiError>) => {
    if (error.response?.status === 401) {
      setStoredToken(null);
      onUnauthorized?.();
    }
    return Promise.reject(error);
  },
);

/** Turn any failure into a sentence worth showing a person. */
export function extractApiError(error: unknown): string {
  const axiosError = error as AxiosError<ApiError>;

  if (axiosError?.response?.data?.error?.message) {
    return axiosError.response.data.error.message;
  }
  if (axiosError?.response?.status === 413) {
    return 'That file is too large to upload.';
  }
  if (axiosError?.code === 'ERR_NETWORK') {
    return 'Cannot reach the server. Check that the backend is running on port 8000.';
  }
  if (axiosError?.response?.status === 422) {
    return 'Some of the details are invalid. Check the form and try again.';
  }
  return 'Something went wrong. Try again.';
}
```

- [ ] **Step 3: Write `frontend/src/services/auth.ts`**

```ts
import { apiClient } from './api';
import type { TokenResponse, User } from '../types/api';

export interface RegisterPayload {
  email: string;
  password: string;
  full_name: string;
}

export const authService = {
  async login(email: string, password: string): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/login', { email, password });
    return data;
  },

  async register(payload: RegisterPayload): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/register', payload);
    return data;
  },

  async me(): Promise<User> {
    const { data } = await apiClient.get<User>('/auth/me');
    return data;
  },
};
```

- [ ] **Step 4: Write `frontend/src/context/ToastContext.tsx`**

```tsx
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { AlertCircle, CheckCircle2, X } from 'lucide-react';

type Tone = 'ok' | 'error';
interface Toast { id: number; message: string; tone: Tone }

const ToastContext = createContext<{ push: (message: string, tone?: Tone) => void } | undefined>(
  undefined,
);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const push = useCallback(
    (message: string, tone: Tone = 'ok') => {
      const id = Date.now() + Math.random();
      setToasts((current) => [...current, { id, message, tone }]);
      window.setTimeout(() => dismiss(id), 5000);
    },
    [dismiss],
  );

  const value = useMemo(() => ({ push }), [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className="pointer-events-auto flex items-start gap-2 rounded-[var(--radius)] border border-rule bg-surface p-3 shadow-[var(--shadow-panel)]"
          >
            {toast.tone === 'ok' ? (
              <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" />
            ) : (
              <AlertCircle size={16} className="mt-0.5 shrink-0 text-gap" aria-hidden="true" />
            )}
            <p className="flex-1 text-sm text-ink">{toast.message}</p>
            <button
              type="button"
              onClick={() => dismiss(toast.id)}
              aria-label="Dismiss"
              className="text-ink-muted hover:text-ink"
            >
              <X size={14} aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) throw new Error('useToast must be used inside a ToastProvider');
  return context;
}
```

- [ ] **Step 5: Write `frontend/src/components/ui/Button.tsx`**

```tsx
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Loader2 } from 'lucide-react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  loading?: boolean;
  children: ReactNode;
}

const VARIANTS: Record<NonNullable<ButtonProps['variant']>, string> = {
  primary: 'bg-pen text-white hover:bg-[var(--pen-hover)] border border-transparent',
  secondary: 'bg-surface text-ink border border-rule hover:border-pen hover:text-pen',
  ghost: 'bg-transparent text-ink-muted border border-transparent hover:text-ink',
  danger: 'bg-transparent text-gap border border-rule hover:border-gap',
};

export function Button({
  variant = 'primary', loading = false, disabled, children, className = '', ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-2 rounded-[var(--radius)] px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
    >
      {loading && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
      {children}
    </button>
  );
}
```

- [ ] **Step 6: Write `frontend/src/components/ui/Field.tsx`**

```tsx
import type { InputHTMLAttributes } from 'react';
import { useId } from 'react';

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: string;
  error?: string;
}

export function Field({ label, hint, error, className = '', ...rest }: FieldProps) {
  const id = useId();
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink">
        {label}
      </label>
      <input
        {...rest}
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        className={`rounded-[var(--radius)] border bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-muted ${
          error ? 'border-gap' : 'border-rule'
        } ${className}`}
      />
      {error ? (
        <p id={`${id}-error`} className="text-xs text-gap">{error}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-xs text-ink-muted">{hint}</p>
      ) : null}
    </div>
  );
}
```

- [ ] **Step 7: Write `frontend/src/context/AuthContext.tsx`**

```tsx
import {
  createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode,
} from 'react';
import { authService, type RegisterPayload } from '../services/auth';
import { getStoredToken, setStoredToken, setUnauthorizedHandler } from '../services/api';
import type { User } from '../types/api';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function restore() {
      if (!getStoredToken()) {
        setLoading(false);
        return;
      }
      try {
        const restored = await authService.me();
        if (!cancelled) setUser(restored);
      } catch {
        setStoredToken(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void restore();
    return () => { cancelled = true; };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const response = await authService.login(email, password);
    setStoredToken(response.access_token);
    setUser(response.user);
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    const response = await authService.register(payload);
    setStoredToken(response.access_token);
    setUser(response.user);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, logout }),
    [user, loading, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside an AuthProvider');
  return context;
}
```

- [ ] **Step 8: Write `frontend/src/pages/Login.tsx`**

```tsx
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { Button } from '../components/ui/Button';
import { Field } from '../components/ui/Field';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await login(email, password);
      navigate('/dashboard', { replace: true });
    } catch (caught) {
      setError(extractApiError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-4">
      <div className="w-full max-w-sm">
        <p className="font-mono text-xs uppercase tracking-[0.14em] text-ink-muted">
          Resume RAG
        </p>
        <h1 className="mt-2 font-display text-3xl font-semibold text-ink">Sign in</h1>
        <p className="mt-1 text-sm text-ink-muted">
          Every answer is drawn from documents you upload.
        </p>

        <form onSubmit={onSubmit} className="mt-7 flex flex-col gap-4" noValidate>
          <Field
            label="Email" type="email" name="email" autoComplete="email" required
            value={email} onChange={(event) => setEmail(event.target.value)}
          />
          <Field
            label="Password" type="password" name="password" autoComplete="current-password"
            required value={password} onChange={(event) => setPassword(event.target.value)}
          />

          {error && (
            <p role="alert" className="rounded-[var(--radius)] bg-gap-soft px-3 py-2 text-sm text-gap">
              {error}
            </p>
          )}

          <Button type="submit" loading={submitting}>Sign in</Button>
        </form>

        <p className="mt-5 text-sm text-ink-muted">
          No account?{' '}
          <Link to="/register" className="font-medium text-pen underline underline-offset-2">
            Create one
          </Link>
        </p>
      </div>
    </main>
  );
}
```

- [ ] **Step 9: Write `frontend/src/pages/Register.tsx`**

```tsx
import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { Button } from '../components/ui/Button';
import { Field } from '../components/ui/Field';

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError('');

    if (password.length < 8) {
      setError('Use at least 8 characters.');
      return;
    }

    setSubmitting(true);
    try {
      await register({ email, password, full_name: fullName });
      navigate('/dashboard', { replace: true });
    } catch (caught) {
      setError(extractApiError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-4">
      <div className="w-full max-w-sm">
        <p className="font-mono text-xs uppercase tracking-[0.14em] text-ink-muted">
          Resume RAG
        </p>
        <h1 className="mt-2 font-display text-3xl font-semibold text-ink">
          Create your account
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Your documents stay yours. Nobody else can query them.
        </p>

        <form onSubmit={onSubmit} className="mt-7 flex flex-col gap-4" noValidate>
          <Field
            label="Full name" name="full_name" autoComplete="name" required
            value={fullName} onChange={(event) => setFullName(event.target.value)}
          />
          <Field
            label="Email" type="email" name="email" autoComplete="email" required
            value={email} onChange={(event) => setEmail(event.target.value)}
          />
          <Field
            label="Password" type="password" name="password" autoComplete="new-password"
            required hint="At least 8 characters"
            value={password} onChange={(event) => setPassword(event.target.value)}
          />

          {error && (
            <p role="alert" className="rounded-[var(--radius)] bg-gap-soft px-3 py-2 text-sm text-gap">
              {error}
            </p>
          )}

          <Button type="submit" loading={submitting}>Create account</Button>
        </form>

        <p className="mt-5 text-sm text-ink-muted">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-pen underline underline-offset-2">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
```

- [ ] **Step 10: Write `frontend/src/components/RequireAuth.tsx`**

```tsx
import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-paper">
        <p className="font-mono text-xs uppercase tracking-widest text-ink-muted">Loading</p>
      </div>
    );
  }

  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return <>{children}</>;
}
```

- [ ] **Step 11: Write `frontend/src/App.tsx`**

```tsx
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { RequireAuth } from './components/RequireAuth';
import { AppLayout } from './layouts/AppLayout';
import Login from './pages/Login';
import Register from './pages/Register';
import Dashboard from './pages/Dashboard';
import Documents from './pages/Documents';
import Chat from './pages/Chat';
import Settings from './pages/Settings';

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route
              element={
                <RequireAuth>
                  <AppLayout />
                </RequireAuth>
              }
            >
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/documents" element={<Documents />} />
              <Route path="/chat" element={<Chat />} />
              <Route path="/settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
```

`AppLayout`, `Dashboard`, `Documents`, `Chat`, and `Settings` arrive in Tasks 17-20. To keep
the build green now, create each as a one-line placeholder returning its own name, then
replace them in order.

- [ ] **Step 12: Write the test — `frontend/src/pages/Login.test.tsx`**

```tsx
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Login from './Login';
import { AuthProvider } from '../context/AuthContext';
import { authService } from '../services/auth';

vi.mock('../services/auth', () => ({
  authService: { login: vi.fn(), register: vi.fn(), me: vi.fn() },
}));

function renderLogin() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <Login />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('Login', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders the form', () => {
    renderLogin();
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
  });

  it('submits the credentials', async () => {
    vi.mocked(authService.login).mockResolvedValue({
      access_token: 'token', token_type: 'bearer', expires_in_minutes: 60,
      user: { id: 1, email: 'a@b.com', full_name: 'A', created_at: '2026-01-01T00:00:00Z' },
    });

    renderLogin();
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(authService.login).toHaveBeenCalledWith('a@b.com', 'Str0ngPass!');
    });
  });

  it('shows the server error message', async () => {
    vi.mocked(authService.login).mockRejectedValue({
      response: { status: 401, data: { error: { code: 'auth_error', message: 'Incorrect email or password.', details: {} } } },
    });

    renderLogin();
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.com');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.');
  });
});
```

- [ ] **Step 13: Run the tests and confirm they pass**

```powershell
npm test
```

Expected: 8 passed across both test files.

- [ ] **Step 14: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add frontend
git commit -m "feat(ui): typed API client, auth context, login and register"
```

---

## Task 17: Application shell

**Files:**
- Create: `frontend/src/layouts/AppLayout.tsx`, `frontend/src/components/Sidebar.tsx`, `frontend/src/components/ui/{Card,EmptyState,Skeleton,StatusChip}.tsx`, `frontend/src/pages/Settings.tsx`

**Interfaces:**
- Produces: `AppLayout` (renders `<Outlet />`), `Sidebar`, `Card`, `EmptyState`, `Skeleton`, `StatusChip`

- [ ] **Step 1: Write `frontend/src/components/Sidebar.tsx`**

```tsx
import { NavLink } from 'react-router-dom';
import {
  Briefcase, FileText, LayoutDashboard, MessageSquare, ScanLine, Settings2, Sparkles,
} from 'lucide-react';

const LINKS = [
  { to: '/dashboard', label: 'Dashboard', Icon: LayoutDashboard, ready: true },
  { to: '/documents', label: 'Documents', Icon: FileText, ready: true },
  { to: '/chat', label: 'Chat', Icon: MessageSquare, ready: true },
  { to: '/jobs', label: 'Job applications', Icon: Briefcase, ready: false },
  { to: '/ats', label: 'ATS analyser', Icon: ScanLine, ready: false },
  { to: '/interview', label: 'Interview prep', Icon: Sparkles, ready: false },
  { to: '/settings', label: 'Settings', Icon: Settings2, ready: true },
];

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col gap-1 p-3">
      {LINKS.map(({ to, label, Icon, ready }) =>
        ready ? (
          <NavLink
            key={to}
            to={to}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-[var(--radius)] px-2.5 py-2 text-sm transition-colors ${
                isActive
                  ? 'bg-pen-soft font-medium text-pen'
                  : 'text-ink-muted hover:bg-surface-sunk hover:text-ink'
              }`
            }
          >
            <Icon size={16} aria-hidden="true" />
            {label}
          </NavLink>
        ) : (
          <span
            key={to}
            aria-disabled="true"
            title="Arrives in the next slice"
            className="flex cursor-default items-center gap-2.5 rounded-[var(--radius)] px-2.5 py-2 text-sm text-ink-muted opacity-45"
          >
            <Icon size={16} aria-hidden="true" />
            {label}
          </span>
        ),
      )}
    </nav>
  );
}
```

Slice B's pages are shown as visibly unavailable rather than hidden. A person can see where
the product is going, and nothing routes to a page that does not exist yet.

- [ ] **Step 2: Write `frontend/src/layouts/AppLayout.tsx`**

```tsx
import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { LogOut, Menu, X } from 'lucide-react';
import { Sidebar } from '../components/Sidebar';
import { ThemeToggle } from '../components/ThemeToggle';
import { useAuth } from '../context/AuthContext';

export function AppLayout() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-paper">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-rule bg-surface px-4">
        <button
          type="button"
          onClick={() => setMobileOpen((open) => !open)}
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileOpen}
          className="text-ink-muted hover:text-ink lg:hidden"
        >
          {mobileOpen ? <X size={18} /> : <Menu size={18} />}
        </button>

        <span className="font-display text-base font-semibold tracking-tight text-ink">
          Resume RAG
        </span>

        <div className="ml-auto flex items-center gap-3">
          <ThemeToggle />
          <span className="hidden text-sm text-ink-muted sm:inline">{user?.full_name}</span>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-1.5 text-sm text-ink-muted hover:text-ink"
          >
            <LogOut size={15} aria-hidden="true" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </header>

      <div className="flex">
        <aside className="hidden w-56 shrink-0 border-r border-rule bg-surface lg:block">
          <div className="sticky top-14">
            <Sidebar />
          </div>
        </aside>

        {mobileOpen && (
          <>
            <div
              className="fixed inset-0 top-14 z-20 bg-black/30 lg:hidden"
              onClick={() => setMobileOpen(false)}
              aria-hidden="true"
            />
            <aside className="fixed left-0 top-14 z-30 h-[calc(100vh-3.5rem)] w-56 border-r border-rule bg-surface lg:hidden">
              <Sidebar onNavigate={() => setMobileOpen(false)} />
            </aside>
          </>
        )}

        <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
```

Replace the duplicated `<Menu size={18} />` with `<X size={18} />` in the open branch — the
`X` import exists for that, and shipping the same icon for both states is a bug.

- [ ] **Step 3: Write `frontend/src/components/ui/Card.tsx`**

```tsx
import type { ReactNode } from 'react';

export function Card({
  title, action, children, className = '',
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-[var(--radius-lg)] border border-rule bg-surface ${className}`}>
      {(title || action) && (
        <header className="flex items-center justify-between border-b border-rule px-4 py-3">
          {title && (
            <h2 className="font-mono text-xs uppercase tracking-[0.12em] text-ink-muted">
              {title}
            </h2>
          )}
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}
```

- [ ] **Step 4: Write `frontend/src/components/ui/EmptyState.tsx`**

```tsx
import type { ReactNode } from 'react';

export function EmptyState({
  title, description, action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-[var(--radius-lg)] border border-dashed border-rule px-6 py-12 text-center">
      <p className="font-display text-lg text-ink">{title}</p>
      <p className="max-w-sm text-sm text-ink-muted">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
```

Empty states name the next action rather than apologise. "No documents yet" is a fact;
"Upload a resume to start asking questions" is a direction.

- [ ] **Step 5: Write `frontend/src/components/ui/Skeleton.tsx`**

```tsx
export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-[var(--radius)] bg-surface-sunk ${className}`}
    />
  );
}
```

- [ ] **Step 6: Write `frontend/src/components/ui/StatusChip.tsx`**

```tsx
import type { ProcessingStatus } from '../../types/api';

const STYLES: Record<ProcessingStatus, { label: string; className: string }> = {
  pending: { label: 'Queued', className: 'bg-surface-sunk text-ink-muted' },
  processing: { label: 'Processing', className: 'bg-pen-soft text-pen' },
  completed: { label: 'Ready', className: 'bg-ok-soft text-ok' },
  failed: { label: 'Failed', className: 'bg-gap-soft text-gap' },
};

export function StatusChip({ status }: { status: ProcessingStatus }) {
  const { label, className } = STYLES[status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider ${className}`}
    >
      {label}
    </span>
  );
}
```

- [ ] **Step 7: Write `frontend/src/pages/Settings.tsx`**

```tsx
import { useAuth } from '../context/AuthContext';
import { ThemeToggle } from '../components/ThemeToggle';
import { Card } from '../components/ui/Card';

export default function Settings() {
  const { user } = useAuth();

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="font-display text-2xl font-semibold text-ink">Settings</h1>

      <div className="mt-6 flex flex-col gap-4">
        <Card title="Account">
          <dl className="grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
            <dt className="text-ink-muted">Name</dt>
            <dd className="text-ink">{user?.full_name}</dd>
            <dt className="text-ink-muted">Email</dt>
            <dd className="font-mono text-ink">{user?.email}</dd>
          </dl>
        </Card>

        <Card title="Appearance">
          <div className="flex items-center justify-between gap-4">
            <p className="text-sm text-ink-muted">
              System follows your operating system setting.
            </p>
            <ThemeToggle />
          </div>
        </Card>
      </div>
    </div>
  );
}
```

- [ ] **Step 8: Verify the shell renders in both themes**

```powershell
npm run dev
```

Sign in, then check: sidebar navigation works, the theme toggle switches light and dark
with no unstyled flash, the layout collapses cleanly at 360px width, and tabbing shows a
visible indigo focus ring on every control.

- [ ] **Step 9: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add frontend
git commit -m "feat(ui): app shell, sidebar, and shared primitives"
```

---

## Task 18: Documents page

**Files:**
- Create: `frontend/src/services/documents.ts`, `frontend/src/hooks/useDocuments.ts`, `frontend/src/components/documents/{UploadDropzone,DocumentTable,DocumentDetailPanel}.tsx`, `frontend/src/pages/Documents.tsx`, `frontend/src/pages/Documents.test.tsx`

**Interfaces:**
- Produces: `documentService` with `list(params)`, `upload(file, documentType)`, `get(id)`, `remove(id)`;
  `useDocuments()` returning `{ documents, total, loading, error, refresh, upload, remove, uploading }`

- [ ] **Step 1: Write `frontend/src/services/documents.ts`**

```ts
import { apiClient } from './api';
import type { DocumentDetail, DocumentList, DocumentType } from '../types/api';

export const documentService = {
  async list(params: { document_type?: DocumentType; search?: string } = {}): Promise<DocumentList> {
    const { data } = await apiClient.get<DocumentList>('/documents', { params });
    return data;
  },

  async upload(file: File, documentType: DocumentType) {
    const form = new FormData();
    form.append('file', file);
    form.append('document_type', documentType);
    const { data } = await apiClient.post('/documents/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async get(id: number): Promise<DocumentDetail> {
    const { data } = await apiClient.get<DocumentDetail>(`/documents/${id}`);
    return data;
  },

  async remove(id: number): Promise<void> {
    await apiClient.delete(`/documents/${id}`);
  },
};
```

- [ ] **Step 2: Write `frontend/src/hooks/useDocuments.ts`**

```ts
import { useCallback, useEffect, useState } from 'react';
import { documentService } from '../services/documents';
import { extractApiError } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { DocumentSummary, DocumentType } from '../types/api';

export function useDocuments(filters: { document_type?: DocumentType; search?: string }) {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const { push } = useToast();

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await documentService.list(filters);
      setDocuments(data.items);
    } catch (caught) {
      setError(extractApiError(caught));
    } finally {
      setLoading(false);
    }
  }, [filters.document_type, filters.search]);

  useEffect(() => {
    const timer = window.setTimeout(() => void refresh(), filters.search ? 300 : 0);
    return () => window.clearTimeout(timer);
  }, [refresh, filters.search]);

  const upload = useCallback(
    async (file: File, documentType: DocumentType) => {
      setUploading(true);
      try {
        await documentService.upload(file, documentType);
        push(`${file.name} is ready to query.`);
        await refresh();
      } catch (caught) {
        push(extractApiError(caught), 'error');
      } finally {
        setUploading(false);
      }
    },
    [push, refresh],
  );

  const remove = useCallback(
    async (id: number, filename: string) => {
      try {
        await documentService.remove(id);
        push(`Deleted ${filename}.`);
        await refresh();
      } catch (caught) {
        push(extractApiError(caught), 'error');
      }
    },
    [push, refresh],
  );

  return { documents, total: documents.length, loading, uploading, error, refresh, upload, remove };
}
```

The search debounce is 300ms; an empty search refreshes immediately so filter changes feel
instant.

- [ ] **Step 3: Write `frontend/src/components/documents/UploadDropzone.tsx`**

```tsx
import { useRef, useState, type DragEvent } from 'react';
import { UploadCloud } from 'lucide-react';
import { Button } from '../ui/Button';
import { DOCUMENT_TYPE_LABELS, type DocumentType } from '../../types/api';

const ACCEPTED = '.pdf,.docx,.txt,.md';

export function UploadDropzone({
  onUpload, uploading,
}: {
  onUpload: (file: File, documentType: DocumentType) => Promise<void>;
  uploading: boolean;
}) {
  const [documentType, setDocumentType] = useState<DocumentType>('resume');
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (file) void onUpload(file, documentType);
    if (inputRef.current) inputRef.current.value = '';
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    handleFiles(event.dataTransfer.files);
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex items-center gap-2 text-sm">
        <span className="text-ink-muted">Upload as</span>
        <select
          value={documentType}
          onChange={(event) => setDocumentType(event.target.value as DocumentType)}
          className="rounded-[var(--radius)] border border-rule bg-surface px-2 py-1.5 text-sm text-ink"
        >
          {Object.entries(DOCUMENT_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>

      <div
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex flex-col items-center gap-2 rounded-[var(--radius-lg)] border border-dashed px-6 py-10 text-center transition-colors ${
          dragging ? 'border-pen bg-pen-soft' : 'border-rule'
        }`}
      >
        <UploadCloud size={22} className="text-ink-muted" aria-hidden="true" />
        <p className="text-sm text-ink">Drop a file here</p>
        <p className="font-mono text-xs text-ink-muted">PDF · DOCX · TXT · MD · up to 10 MB</p>

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED}
          className="sr-only"
          id="document-file-input"
          onChange={(event) => handleFiles(event.target.files)}
        />
        <Button
          type="button"
          variant="secondary"
          loading={uploading}
          onClick={() => inputRef.current?.click()}
          className="mt-1"
        >
          Choose a file
        </Button>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Write `frontend/src/components/documents/DocumentTable.tsx`**

```tsx
import { Trash2 } from 'lucide-react';
import { StatusChip } from '../ui/StatusChip';
import { DOCUMENT_TYPE_LABELS, type DocumentSummary } from '../../types/api';

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DocumentTable({
  documents, onSelect, onDelete,
}: {
  documents: DocumentSummary[];
  onSelect: (id: number) => void;
  onDelete: (id: number, filename: string) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[42rem] border-collapse text-sm">
        <thead>
          <tr className="border-b border-rule text-left">
            {['Document', 'Type', 'Size', 'Chunks', 'Status', ''].map((heading) => (
              <th
                key={heading}
                scope="col"
                className="px-3 py-2 font-mono text-[11px] uppercase tracking-wider text-ink-muted"
              >
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {documents.map((document) => (
            <tr key={document.id} className="border-b border-rule last:border-0">
              <td className="px-3 py-2.5">
                <button
                  type="button"
                  onClick={() => onSelect(document.id)}
                  className="text-left font-medium text-ink hover:text-pen hover:underline"
                >
                  {document.filename}
                </button>
                {document.error_message && (
                  <p className="mt-0.5 text-xs text-gap">{document.error_message}</p>
                )}
              </td>
              <td className="px-3 py-2.5 text-ink-muted">
                {DOCUMENT_TYPE_LABELS[document.document_type]}
              </td>
              <td className="px-3 py-2.5 font-mono text-xs text-ink-muted">
                {formatSize(document.size_bytes)}
              </td>
              <td className="px-3 py-2.5 font-mono text-xs text-ink-muted">
                {document.chunk_count}
              </td>
              <td className="px-3 py-2.5">
                <StatusChip status={document.processing_status} />
              </td>
              <td className="px-3 py-2.5 text-right">
                <button
                  type="button"
                  onClick={() => onDelete(document.id, document.filename)}
                  aria-label={`Delete ${document.filename}`}
                  className="text-ink-muted hover:text-gap"
                >
                  <Trash2 size={15} aria-hidden="true" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
```

- [ ] **Step 5: Write `frontend/src/components/documents/DocumentDetailPanel.tsx`**

A right-hand slide-over. It takes `documentId: number | null` and `onClose: () => void`,
fetches via `documentService.get(documentId)` in an effect, shows three `Skeleton` bars
while loading, and renders each chunk as a bordered block with the section name and page in
`font-mono text-xs text-ink-muted` above the content. Close on the `X` button and on
`Escape` via a `keydown` listener. Use `role="dialog"` and `aria-modal="true"` with an
`aria-label` of the filename.

- [ ] **Step 6: Write `frontend/src/pages/Documents.tsx`**

Compose the page: an `h1` reading `Documents`, the `UploadDropzone`, a filter row with a
search input and a document-type `select`, then `DocumentTable`. While `loading`, render
four `Skeleton` rows. When `documents.length === 0` and not loading, render `EmptyState`
with title `No documents yet` and description `Upload a resume and a job description to
start asking questions grounded in your own material.` Track `selectedId` state and render
`DocumentDetailPanel`.

- [ ] **Step 7: Write the test — `frontend/src/pages/Documents.test.tsx`**

```tsx
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Documents from './Documents';
import { ToastProvider } from '../context/ToastContext';
import { documentService } from '../services/documents';
import type { DocumentSummary } from '../types/api';

vi.mock('../services/documents', () => ({
  documentService: { list: vi.fn(), upload: vi.fn(), get: vi.fn(), remove: vi.fn() },
}));

const RESUME: DocumentSummary = {
  id: 1, filename: 'resume.pdf', document_type: 'resume', file_type: 'pdf',
  size_bytes: 24576, processing_status: 'completed', chunk_count: 7,
  error_message: null, upload_date: '2026-08-12T10:00:00Z',
};

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Documents />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('Documents', () => {
  beforeEach(() => vi.clearAllMocks());

  it('shows the empty state when there is nothing', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 0, items: [] });
    renderPage();
    expect(await screen.findByText('No documents yet')).toBeInTheDocument();
  });

  it('lists documents with their status and chunk count', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 1, items: [RESUME] });
    renderPage();

    expect(await screen.findByText('resume.pdf')).toBeInTheDocument();
    expect(screen.getByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
  });

  it('uploads a chosen file', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 0, items: [] });
    vi.mocked(documentService.upload).mockResolvedValue(RESUME);
    renderPage();

    await screen.findByText('No documents yet');
    const file = new File(['SKILLS\nJava'], 'resume.txt', { type: 'text/plain' });
    await userEvent.upload(document.getElementById('document-file-input') as HTMLInputElement, file);

    await waitFor(() => expect(documentService.upload).toHaveBeenCalled());
  });

  it('deletes a document', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 1, items: [RESUME] });
    vi.mocked(documentService.remove).mockResolvedValue(undefined);
    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: 'Delete resume.pdf' }));
    await waitFor(() => expect(documentService.remove).toHaveBeenCalledWith(1));
  });

  it('surfaces a failed document error', async () => {
    vi.mocked(documentService.list).mockResolvedValue({
      total: 1,
      items: [{ ...RESUME, processing_status: 'failed', chunk_count: 0,
                error_message: 'The document contains no readable text.' }],
    });
    renderPage();

    expect(await screen.findByText('Failed')).toBeInTheDocument();
    expect(screen.getByText(/no readable text/)).toBeInTheDocument();
  });
});
```

- [ ] **Step 8: Run the tests and confirm they pass**

```powershell
npm test
```

Expected: 13 passed across three files.

- [ ] **Step 9: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add frontend
git commit -m "feat(ui): documents page with drag-drop upload and detail panel"
```

---

## Task 19: Chat page and the citation source panel

This task carries the design signature. Build it with more care than the rest.

**Files:**
- Create: `frontend/src/services/chat.ts`, `frontend/src/components/chat/{AnswerText,SourcePanel,MessageBubble,SuggestedQuestions}.tsx`, `frontend/src/pages/Chat.tsx`, `frontend/src/components/chat/AnswerText.test.tsx`, `frontend/src/pages/Chat.test.tsx`

**Interfaces:**
- Produces: `chatService` with `ask(payload)`, `listSessions()`, `getSession(id)`, `deleteSession(id)`;
  `AnswerText({ answer, sources, onCite })`; `SourcePanel({ source, onClose })`

- [ ] **Step 1: Write `frontend/src/services/chat.ts`**

```ts
import { apiClient } from './api';
import type {
  ChatResponse, ChatSession, DocumentType,
} from '../types/api';

export interface AskPayload {
  question: string;
  session_id?: number;
  document_types?: DocumentType[];
  document_ids?: number[];
}

export const chatService = {
  async ask(payload: AskPayload): Promise<ChatResponse> {
    const { data } = await apiClient.post<ChatResponse>('/chat', payload);
    return data;
  },

  async listSessions() {
    const { data } = await apiClient.get<{ total: number; items: Array<{ id: number; title: string; created_at: string }> }>('/chat');
    return data;
  },

  async getSession(id: number): Promise<ChatSession> {
    const { data } = await apiClient.get<ChatSession>(`/chat/${id}`);
    return data;
  },

  async deleteSession(id: number): Promise<void> {
    await apiClient.delete(`/chat/${id}`);
  },
};
```

- [ ] **Step 2: Write `frontend/src/components/chat/AnswerText.tsx`**

```tsx
import { Fragment, type ReactNode } from 'react';
import type { Source } from '../../types/api';

const CITATION = /\[(\d{1,2})\]/g;

/**
 * Render an answer with its [n] markers turned into buttons.
 *
 * A marker with no matching source is left as plain text rather than rendered
 * as a dead control, so a model that cites [9] against five sources cannot
 * produce a citation that goes nowhere.
 */
export function AnswerText({
  answer, sources, onCite,
}: {
  answer: string;
  sources: Source[];
  onCite: (source: Source) => void;
}) {
  const byIndex = new Map(sources.map((source) => [source.index, source]));
  const parts: ReactNode[] = [];
  let cursor = 0;
  let key = 0;

  for (const match of answer.matchAll(CITATION)) {
    const start = match.index ?? 0;
    if (start > cursor) parts.push(<Fragment key={key++}>{answer.slice(cursor, start)}</Fragment>);

    const source = byIndex.get(Number(match[1]));
    if (source) {
      parts.push(
        <button
          key={key++}
          type="button"
          onClick={() => onCite(source)}
          aria-label={`Show source ${source.index}: ${source.filename}${source.section ? `, ${source.section}` : ''}`}
          className="mx-0.5 inline-flex min-w-[1.35rem] items-center justify-center rounded-[3px] border border-pen/40 bg-pen-soft px-1 align-baseline font-mono text-[11px] font-medium text-pen hover:bg-pen hover:text-white"
        >
          {source.index}
        </button>,
      );
    } else {
      parts.push(<Fragment key={key++}>{match[0]}</Fragment>);
    }
    cursor = start + match[0].length;
  }

  if (cursor < answer.length) parts.push(<Fragment key={key++}>{answer.slice(cursor)}</Fragment>);

  return <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-ink">{parts}</p>;
}
```

- [ ] **Step 3: Write `frontend/src/components/chat/SourcePanel.tsx`**

```tsx
import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { Source } from '../../types/api';

/** The signature. Retrieved text sits under a highlighter swipe. */
export function SourcePanel({ source, onClose }: { source: Source | null; onClose: () => void }) {
  useEffect(() => {
    if (!source) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [source, onClose]);

  if (!source) return null;

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-label={`Source ${source.index} from ${source.filename}`}
      className="flex w-full flex-col border-l border-rule bg-surface lg:w-[22rem]"
    >
      <header className="flex items-start justify-between gap-2 border-b border-rule px-4 py-3">
        <div className="min-w-0">
          <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            Source {source.index}
          </p>
          <p className="truncate font-medium text-ink">{source.filename}</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close source" className="text-ink-muted hover:text-ink">
          <X size={16} aria-hidden="true" />
        </button>
      </header>

      <dl className="grid grid-cols-[5.5rem_1fr] gap-y-1.5 border-b border-rule px-4 py-3 font-mono text-xs">
        <dt className="text-ink-muted">Section</dt>
        <dd className="text-ink">{source.section ?? 'Not labelled'}</dd>
        <dt className="text-ink-muted">Page</dt>
        <dd className="text-ink">{source.page ?? '—'}</dd>
        <dt className="text-ink-muted">Chunk</dt>
        <dd className="truncate text-ink">{source.chunk_id}</dd>
        <dt className="text-ink-muted">Similarity</dt>
        <dd className="text-ink">{source.similarity.toFixed(3)}</dd>
      </dl>

      <div className="flex-1 overflow-y-auto px-4 py-4">
        <p className="text-sm leading-relaxed">
          <span className="evidence-mark">{source.content}</span>
        </p>
      </div>

      <footer className="border-t border-rule px-4 py-2.5">
        <p className="text-xs text-ink-muted">
          This is the exact passage the answer was drawn from.
        </p>
      </footer>
    </aside>
  );
}
```

- [ ] **Step 4: Write `frontend/src/components/chat/SuggestedQuestions.tsx`**

```tsx
const QUESTIONS = [
  'Am I a good match for this job?',
  'Which requirements from the job description are missing from my resume?',
  'Which projects from my resume are most relevant to this role?',
  'What should I improve before applying?',
];

export function SuggestedQuestions({ onPick }: { onPick: (question: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {QUESTIONS.map((question) => (
        <button
          key={question}
          type="button"
          onClick={() => onPick(question)}
          className="rounded-full border border-rule px-3 py-1.5 text-left text-sm text-ink-muted transition-colors hover:border-pen hover:text-pen"
        >
          {question}
        </button>
      ))}
    </div>
  );
}
```

- [ ] **Step 5: Write `frontend/src/components/chat/MessageBubble.tsx`**

Renders one turn. For `role === 'user'`, a right-aligned block with `bg-pen-soft text-ink`
and a `rounded-[var(--radius-lg)]` corner. For `role === 'assistant'`, a full-width block
with no bubble chrome, containing `<AnswerText />` and, beneath it, a `Sources` row listing
each cited source as a small mono button reading `[n] filename — section` that calls
`onCite`. When the assistant message has no sources, render the sentence
`No matching passages — this answer is not drawn from your documents.` in `text-gap`.

- [ ] **Step 6: Write `frontend/src/pages/Chat.tsx`**

Three-pane layout: session list (hidden below `lg`), the conversation, and `SourcePanel`.
State: `messages`, `question`, `sending`, `activeSource`, `sessionId`. On submit, append the
user turn optimistically, call `chatService.ask`, append the assistant turn, and store
`session_id`. While `sending`, render an assistant-side `Skeleton` block. On failure, show
the toast from `extractApiError` and remove the optimistic user turn. Before any messages
exist, render `EmptyState` with title `Ask about your documents` and description `Answers
come only from what you have uploaded, with a citation for every claim.` followed by
`SuggestedQuestions`.

- [ ] **Step 7: Write the test — `frontend/src/components/chat/AnswerText.test.tsx`**

```tsx
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { AnswerText } from './AnswerText';
import type { Source } from '../../types/api';

const SOURCE: Source = {
  index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
  chunk_id: '10:0', similarity: 0.8123, content: 'Java, Spring Boot, MySQL',
};

describe('AnswerText', () => {
  it('renders a citation marker as a button', () => {
    render(<AnswerText answer="You know Java [1]." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.getByRole('button', { name: /Show source 1: resume.pdf, Skills/ })).toBeInTheDocument();
  });

  it('calls onCite with the matching source', async () => {
    const onCite = vi.fn();
    render(<AnswerText answer="You know Java [1]." sources={[SOURCE]} onCite={onCite} />);
    await userEvent.click(screen.getByRole('button', { name: /Show source 1/ }));
    expect(onCite).toHaveBeenCalledWith(SOURCE);
  });

  it('leaves an unmatched marker as plain text', () => {
    render(<AnswerText answer="Claim [9]." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByText(/\[9\]/)).toBeInTheDocument();
  });

  it('keeps the surrounding prose intact', () => {
    render(<AnswerText answer="Before [1] after." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.getByText(/Before/)).toBeInTheDocument();
    expect(screen.getByText(/after\./)).toBeInTheDocument();
  });

  it('handles an answer with no markers', () => {
    render(<AnswerText answer="Plain answer." sources={[]} onCite={vi.fn()} />);
    expect(screen.getByText('Plain answer.')).toBeInTheDocument();
  });
});
```

- [ ] **Step 8: Write the test — `frontend/src/pages/Chat.test.tsx`**

```tsx
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Chat from './Chat';
import { ToastProvider } from '../context/ToastContext';
import { chatService } from '../services/chat';

vi.mock('../services/chat', () => ({
  chatService: { ask: vi.fn(), listSessions: vi.fn(), getSession: vi.fn(), deleteSession: vi.fn() },
}));

function renderChat() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Chat />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('Chat', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(chatService.listSessions).mockResolvedValue({ total: 0, items: [] });
  });

  it('shows the empty state first', async () => {
    renderChat();
    expect(await screen.findByText('Ask about your documents')).toBeInTheDocument();
  });

  it('sends a question and shows the grounded answer', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: true, latency_ms: 900,
      answer: 'You know Java and Spring Boot [1].',
      sources: [{
        index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
        chunk_id: '10:0', similarity: 0.81, content: 'Java, Spring Boot, MySQL',
      }],
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'What are my skills?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    expect(await screen.findByText(/You know Java and Spring Boot/)).toBeInTheDocument();
    await waitFor(() => expect(chatService.ask).toHaveBeenCalled());
  });

  it('opens the source panel when a citation is clicked', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: true, latency_ms: 900,
      answer: 'You know Java [1].',
      sources: [{
        index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
        chunk_id: '10:0', similarity: 0.81, content: 'Java, Spring Boot, MySQL',
      }],
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'skills?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    await userEvent.click(await screen.findByRole('button', { name: /Show source 1/ }));
    expect(await screen.findByRole('dialog', { name: /Source 1 from resume.pdf/ })).toBeInTheDocument();
    expect(screen.getByText('Java, Spring Boot, MySQL')).toBeInTheDocument();
  });

  it('shows the ungrounded notice when nothing was retrieved', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: false, latency_ms: 30, sources: [],
      answer: "I couldn't find enough evidence in your uploaded documents to answer this confidently.",
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'Do I know Haskell?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    expect(await screen.findByText(/couldn't find enough evidence/)).toBeInTheDocument();
    expect(screen.getByText(/not drawn from your documents/)).toBeInTheDocument();
  });
});
```

- [ ] **Step 9: Run the tests and confirm they pass**

```powershell
npm test
```

Expected: 22 passed across five files.

- [ ] **Step 10: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add frontend
git commit -m "feat(ui): RAG chat with live citations and evidence source panel"
```

---

## Task 20: Dashboard and full-stack verification

**Files:**
- Create: `frontend/src/pages/Dashboard.tsx`, `backend/app/api/dashboard.py`, `backend/app/schemas/dashboard.py`, `backend/app/services/dashboard_service.py`, `backend/tests/test_dashboard_api.py`
- Modify: `backend/main.py`, `backend/tests/conftest.py`

**Interfaces:**
- Produces: `GET /api/dashboard` returning `DashboardResponse` with
  `total_documents: int`, `resumes: int`, `job_descriptions: int`, `total_chunks: int`,
  `chat_sessions: int`, `documents_by_type: dict[str, int]`, `recent_documents: list[DocumentResponse]`,
  `recent_sessions: list[ChatSessionSummary]`

Slice A's dashboard reports only what Slice A actually knows. Match scores and analytics
charts arrive in Slice C, once there are analyses to chart. Showing a zeroed "Average match
score" card now would be inventing a metric.

- [ ] **Step 1: Write `backend/app/schemas/dashboard.py`**

```python
"""Dashboard aggregate contract."""
from pydantic import BaseModel

from app.schemas.chat import ChatSessionSummary
from app.schemas.document import DocumentResponse


class DashboardResponse(BaseModel):
    """Counts and recent activity for the signed-in user."""

    total_documents: int
    resumes: int
    job_descriptions: int
    total_chunks: int
    chat_sessions: int
    documents_by_type: dict[str, int]
    recent_documents: list[DocumentResponse]
    recent_sessions: list[ChatSessionSummary]
```

- [ ] **Step 2: Write `backend/app/services/dashboard_service.py`**

```python
"""Aggregates for the dashboard. Every query is scoped to one user."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ChatSession, Document, DocumentChunk, DocumentType
from app.schemas.chat import ChatSessionSummary
from app.schemas.dashboard import DashboardResponse
from app.schemas.document import DocumentResponse


class DashboardService:
    """Builds the dashboard payload in a fixed number of queries."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def build(self, user_id: int) -> DashboardResponse:
        """Return counts and recent activity for one user."""
        by_type_rows = self._db.execute(
            select(Document.document_type, func.count(Document.id))
            .where(Document.user_id == user_id)
            .group_by(Document.document_type)
        ).all()
        by_type = {document_type.value: count for document_type, count in by_type_rows}

        total_chunks = int(
            self._db.execute(
                select(func.count(DocumentChunk.id)).where(DocumentChunk.user_id == user_id)
            ).scalar_one()
        )
        session_count = int(
            self._db.execute(
                select(func.count(ChatSession.id)).where(ChatSession.user_id == user_id)
            ).scalar_one()
        )

        recent_documents = list(
            self._db.execute(
                select(Document)
                .where(Document.user_id == user_id)
                .order_by(Document.upload_date.desc(), Document.id.desc())
                .limit(5)
            ).scalars().all()
        )
        recent_sessions = list(
            self._db.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
                .limit(5)
            ).scalars().all()
        )

        return DashboardResponse(
            total_documents=sum(by_type.values()),
            resumes=by_type.get(DocumentType.RESUME.value, 0),
            job_descriptions=by_type.get(DocumentType.JOB_DESCRIPTION.value, 0),
            total_chunks=total_chunks,
            chat_sessions=session_count,
            documents_by_type=by_type,
            recent_documents=[DocumentResponse.model_validate(d) for d in recent_documents],
            recent_sessions=[ChatSessionSummary.model_validate(s) for s in recent_sessions],
        )
```

- [ ] **Step 3: Write `backend/app/api/dashboard.py`**

```python
"""Dashboard route."""
from fastapi import APIRouter

from app.deps import CurrentUser, DbSession
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
async def get_dashboard(current_user: CurrentUser, db: DbSession) -> DashboardResponse:
    """Return counts and recent activity for the signed-in user."""
    return DashboardService(db).build(current_user.id)
```

Mount it in `main.py` and add `application.include_router(dashboard_router.router)` to the
`client` fixture in `conftest.py`, exactly as with the previous routers.

- [ ] **Step 4: Write the test — `backend/tests/test_dashboard_api.py`**

```python
"""Dashboard counts, scoped strictly to the signed-in user."""
import io

from fastapi.testclient import TestClient

DASHBOARD = "/api/dashboard"


def _upload(client: TestClient, name: str, document_type: str) -> None:
    response = client.post(
        "/api/documents/upload",
        files={"file": (name, io.BytesIO(b"SKILLS\nJava and Spring Boot"), "text/plain")},
        data={"document_type": document_type},
    )
    assert response.status_code == 201, response.text


def test_dashboard_requires_authentication(client: TestClient) -> None:
    assert client.get(DASHBOARD).status_code == 401


def test_empty_dashboard_is_all_zeros(auth_client: TestClient) -> None:
    body = auth_client.get(DASHBOARD).json()
    assert body["total_documents"] == 0
    assert body["total_chunks"] == 0
    assert body["recent_documents"] == []


def test_counts_reflect_uploads(auth_client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")
    _upload(auth_client, "jd.txt", "job_description")

    body = auth_client.get(DASHBOARD).json()
    assert body["total_documents"] == 2
    assert body["resumes"] == 1
    assert body["job_descriptions"] == 1
    assert body["total_chunks"] > 0
    assert len(body["recent_documents"]) == 2


def test_chat_sessions_are_counted(auth_client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")
    auth_client.post("/api/chat", json={"question": "What are my skills?"})

    body = auth_client.get(DASHBOARD).json()
    assert body["chat_sessions"] == 1
    assert len(body["recent_sessions"]) == 1


def test_another_users_documents_are_not_counted(auth_client: TestClient, client: TestClient) -> None:
    _upload(auth_client, "resume.txt", "resume")

    other = client.post(
        "/api/auth/register",
        json={"email": "zoe@example.com", "password": "Str0ngPass!", "full_name": "Zoe"},
    ).json()["access_token"]

    body = client.get(DASHBOARD, headers={"Authorization": f"Bearer {other}"}).json()
    assert body["total_documents"] == 0
    assert body["total_chunks"] == 0
```

- [ ] **Step 5: Write `frontend/src/pages/Dashboard.tsx`**

An `h1` reading `Dashboard` with the user's first name in a `font-mono` eyebrow above it.
Then a four-card stat row: Documents, Resumes, Job descriptions, Indexed passages — each a
`Card` with the number in `font-display text-3xl` and the label in `font-mono text-xs
uppercase tracking-wider text-ink-muted`. Below, two `Card`s side by side on `lg`: `Recent
documents` listing filename plus `StatusChip`, and `Recent conversations` listing title plus
date, each linking to `/chat`. While loading, render four `Skeleton` cards. When
`total_documents === 0`, replace the whole lower area with an `EmptyState` titled `Nothing
indexed yet` described as `Upload a resume and a job description, then ask your first
question.` with a `Button` linking to `/documents`.

Fetch through a `dashboardService.get()` added to `frontend/src/services/dashboard.ts`,
following the same shape as `documentService`.

- [ ] **Step 6: Run every test in both applications**

```powershell
Set-Location D:\Projects\RAG_PRO\backend
.venv\Scripts\python.exe -m pytest -v -m "not slow"

Set-Location D:\Projects\RAG_PRO\frontend
npm test
npx tsc --noEmit
```

Expected: all backend tests pass, all frontend tests pass, and TypeScript reports no errors.

- [ ] **Step 7: Full manual walkthrough**

Run the backend on port 8000 and the frontend on 5173, then walk the whole flow in a
browser:

1. Register a new account — lands on the dashboard.
2. Upload `samples/sample_resume.txt` as Resume — status reaches Ready with a chunk count above zero.
3. Upload `samples/sample_job_description.txt` as Job description.
4. Open a document and confirm the detail panel shows chunks labelled `Skills`, `Experience`, `Education`.
5. In Chat, ask "Which requirements from the job description are missing from my resume?"
6. Confirm the answer names Kubernetes and Docker, and carries `[1]`-style citations.
7. Click a citation — the source panel opens with the passage under the highlighter.
8. Confirm at least one source is from the resume and one from the job description.
9. Ask "Do I have experience with Haskell?" — confirm the answer declines rather than inventing.
10. Toggle light, dark, and system — no unstyled flash, all text readable in both.
11. Narrow the window to 360px — no horizontal scroll on any page.
12. Tab through each page — focus is always visible.
13. Sign out, sign back in — session and documents are still there.
14. Register a second account — confirm it sees zero documents and cannot answer from the first account's material.

Step 14 is the security acceptance test. If the second account can see anything belonging to
the first, stop and fix it before Slice B.

- [ ] **Step 8: Commit**

```powershell
Set-Location D:\Projects\RAG_PRO
git add .
git commit -m "feat: dashboard aggregate endpoint and Slice A dashboard page"
```

---

## Slice A completion report

After Task 20, report:

1. What was implemented, per task.
2. Files created and modified.
3. How to run and test it.
4. Any issues found, including anything deferred to Slice B or C.

Then stop for review before starting Slice B.

## Deferred to later slices, deliberately

- **Job match, ATS, skill engine, interview questions, resume improvement** — Slice B.
- **Job application workspace** — Slice B. `JobApplication`, `JobMatch`, `Skill`,
  `DocumentSkill`, and `AnalysisResult` tables already exist so no migration is needed.
- **Analytics charts, Recharts wiring, average match score** — Slice C, once analyses exist.
- **Docker** — Slice C, written but unverifiable on this machine.
- **README with Mermaid architecture diagram** — Slice C.
- **Background job processing** — not planned. Ingestion is synchronous and completes in
  under a second for documents of this size. Introducing a queue would add Redis and a
  worker for no benefit at this scale.
- **Hybrid BM25 retrieval and cross-encoder reranking** — rejected in the design. The
  retriever is behind an interface if retrieval quality later proves insufficient.




