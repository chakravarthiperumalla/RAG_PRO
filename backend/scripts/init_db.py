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
