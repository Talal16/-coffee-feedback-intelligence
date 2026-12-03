from cfi.db.base import Base
from cfi.db import models  # noqa: F401
from cfi.db.session import engine


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)
