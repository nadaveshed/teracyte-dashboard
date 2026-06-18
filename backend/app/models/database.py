from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ALEMBIC_CFG_PATH = _BACKEND_DIR / "alembic.ini"


class Base(DeclarativeBase):
    pass


class ImageRecord(Base):
    """One row per microscopy snapshot stored locally.

    image_id              — unique key from the TeraCyte API
    histogram_json        — JSON list of 256 grey-level counts
    image_data_base64     — raw PNG (input for CLAHE)
    processed_image_base64— CLAHE output, set by the background worker
    """

    __tablename__ = "image_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    image_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    intensity_average: Mapped[float] = mapped_column(Float)
    focus_score: Mapped[float] = mapped_column(Float)
    classification_label: Mapped[str] = mapped_column(String(64), index=True)
    histogram_json: Mapped[str] = mapped_column(Text)
    image_data_base64: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processed_image_base64: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    @property
    def histogram(self) -> list[int]:
        return json.loads(self.histogram_json)


engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    pool_size=10,
    max_overflow=5,
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_wal_mode(dbapi_connection, _connection_record):
    """Enable WAL mode — concurrent readers don't block on a single writer."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Never share a Session across threads; always close in a finally block.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Run `alembic upgrade head` — creates or migrates the DB schema.
    Retries once on disk I/O error (happens with stale WAL/SHM files on NTFS bind-mounts).
    """
    import time
    try:
        _run_alembic_migrations()
    except Exception as exc:
        if "disk I/O" in str(exc):
            logger.warning("Alembic disk I/O error — cleaning WAL and retrying: %s", exc)
            _try_wal_cleanup()
            time.sleep(1)
            _run_alembic_migrations()
        else:
            raise
    logger.info("Database schema is up to date")


def _try_wal_cleanup() -> None:
    """Best-effort WAL checkpoint to clear stale SHM/WAL files."""
    try:
        db_path = settings.database_url.replace("sqlite:///", "").replace("sqlite+pysqlite:///", "")
        import sqlite3
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
        logger.info("WAL checkpoint complete")
    except Exception as exc:
        logger.warning("WAL checkpoint failed (non-fatal): %s", exc)


def _run_alembic_migrations() -> None:
    cfg = AlembicConfig(str(_ALEMBIC_CFG_PATH))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    alembic_command.upgrade(cfg, "head")
    logger.info("Alembic upgrade head complete")


def get_db():
    """FastAPI dependency: yield a DB session, close it after the request.

    Note: asyncio.to_thread callers must NOT use this — create SessionLocal()
    inside the thread closure to avoid crossing thread boundaries.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
