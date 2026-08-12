"""Shared pytest configuration. Guarantees `app` is importable."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("JWT_SECRET", "test-secret-not-used-in-production")
os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("MYSQL_PASSWORD", "test-password")
