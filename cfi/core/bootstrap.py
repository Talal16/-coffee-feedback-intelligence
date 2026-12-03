"""Development-only schema bootstrap.

Production databases must be upgraded with Alembic before the API is started.
"""
from cfi.core.config import get_settings
from cfi.db.base import Base
from cfi.db import models  # noqa: F401
from cfi.db.session import engine


def create_schema() -> None:
    if get_settings().app_env != "development":
        raise RuntimeError("create_all is disabled outside development; run Alembic migrations")
    Base.metadata.create_all(bind=engine)
