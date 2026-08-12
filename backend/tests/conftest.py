"""Shared pytest configuration. Guarantees `app` is importable."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# backend/tests/conftest.py -> backend/tests -> backend -> repository root
_REPO_ROOT = Path(__file__).resolve().parents[2]

# These placeholders only apply when no .env exists yet (e.g. a fresh clone
# before secrets are provisioned), so Settings() doesn't raise a
# ValidationError during test collection. Once .env exists, real values must
# flow through untouched — setting these unconditionally would take priority
# over the .env file (pydantic-settings ranks real env vars above dotenv
# values) and silently break tests that need real credentials.
if not (_REPO_ROOT / ".env").exists():
    os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
    os.environ.setdefault("GROQ_API_KEY", "test-key")
    os.environ.setdefault("MYSQL_PASSWORD", "test-password")
