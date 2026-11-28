"""VayuShield AI Database Engine and Session Management."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app.config import get_settings

settings = get_settings()

# Configure SQLite check_same_thread for concurrency
connect_args = {}
pool_kwargs: dict[str, Any] = {}
if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    if ":memory:" in settings.database_url:
        pool_kwargs["poolclass"] = StaticPool
    else:
        pool_kwargs["poolclass"] = NullPool

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    echo=False,
    future=True,
    **pool_kwargs,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


class Base(DeclarativeBase):
    """Declarative Base for SQLAlchemy models."""

    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI Dependency for database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Initialize database tables and ensure schema is up-to-date."""
    Base.metadata.create_all(bind=engine)
    if settings.database_url.startswith("sqlite"):
        with engine.connect() as conn:
            result = conn.exec_driver_sql("PRAGMA table_info(community_actions)")
            existing_cols = {row[1] for row in result}
            if existing_cols:
                if "verified_by_reviewer_id" not in existing_cols:
                    conn.exec_driver_sql(
                        "ALTER TABLE community_actions ADD COLUMN verified_by_reviewer_id VARCHAR(100)"
                    )
                if "verified_at" not in existing_cols:
                    conn.exec_driver_sql(
                        "ALTER TABLE community_actions ADD COLUMN verified_at VARCHAR(50)"
                    )
                if "reviewer_notes" not in existing_cols:
                    conn.exec_driver_sql(
                        "ALTER TABLE community_actions ADD COLUMN reviewer_notes TEXT"
                    )
                conn.commit()
