from collections.abc import Generator
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


class DatabaseConfigurationError(RuntimeError):
    """Raised when DATABASE_URL is missing or PostgreSQL is unreachable."""


def _require_database_url() -> str:
    if not settings.database_url:
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Copy .env.example to .env and set "
            "DATABASE_URL=postgresql+psycopg://<user>:<password>@localhost:5432/<dbname> "
            "pointing to your local PostgreSQL installation."
        )
    return settings.database_url


_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        url = _require_database_url()
        _engine = create_engine(url, pool_pre_ping=True, future=True)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _SessionLocal


def verify_database_connection() -> None:
    """Verify PostgreSQL connectivity at startup with an actionable error message."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except DatabaseConfigurationError:
        raise
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL connectivity check failed: %s", exc.__class__.__name__)
        raise DatabaseConfigurationError(
            "Could not connect to PostgreSQL using DATABASE_URL. "
            "Verify that your local PostgreSQL server is running, the database exists, "
            "and the username/password/port in .env are correct."
        ) from exc


def get_db() -> Generator[Session, None, None]:
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
