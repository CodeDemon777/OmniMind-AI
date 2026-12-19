from collections.abc import Generator
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database() -> dict[str, str | bool | None]:
    """Verify PostgreSQL connectivity and pgvector extension availability."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version_row = conn.execute(text("SHOW server_version")).scalar_one()
            ext_row = conn.execute(
                text(
                    "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
                )
            ).scalar_one_or_none()
        return {
            "connected": True,
            "postgres_version": str(version_row),
            "pgvector_enabled": ext_row is not None,
            "pgvector_version": str(ext_row) if ext_row else None,
            "error": None,
        }
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", exc)
        return {
            "connected": False,
            "postgres_version": None,
            "pgvector_enabled": False,
            "pgvector_version": None,
            "error": str(exc),
        }
