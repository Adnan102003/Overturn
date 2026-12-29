"""SQLAlchemy engine and session management (SQLite WAL + PostgreSQL/pgvector compatible)."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Shared declarative base for all Overturn ORM models."""


_engines: dict[str, Engine] = {}
_session_factories: dict[str, sessionmaker[Session]] = {}


def _prepare_sqlite_path(database_url: str) -> None:
    if database_url.startswith("sqlite:///") and ":memory:" not in database_url:
        raw_path = database_url[len("sqlite:///"):]
        path = Path(raw_path)
        if path.parent and str(path.parent) not in ("", "."):
            os.makedirs(path.parent, exist_ok=True)


def get_engine(database_url: str) -> Engine:
    if database_url in _engines:
        return _engines[database_url]

    _prepare_sqlite_path(database_url)
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"future": True, "pool_pre_ping": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    else:
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20

    engine = create_engine(database_url, **kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    _engines[database_url] = engine
    return engine


def get_session_factory(database_url: str) -> sessionmaker[Session]:
    if database_url not in _session_factories:
        engine = get_engine(database_url)
        _session_factories[database_url] = sessionmaker(
            bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
        )
    return _session_factories[database_url]


@contextmanager
def session_scope(database_url: str) -> Generator[Session, None, None]:
    factory = get_session_factory(database_url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _ensure_research_acl_columns(engine: Engine) -> None:
    """Safely add nullable RBAC/ownership columns on pre-existing SQLite databases."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        for table, cols in (
            (
                "benchmark_datasets",
                (
                    ("workspace_id", "VARCHAR(36)"),
                    ("created_by", "VARCHAR(36)"),
                    ("visibility", "VARCHAR(24) NOT NULL DEFAULT 'public'"),
                ),
            ),
            (
                "experiments",
                (
                    ("workspace_id", "VARCHAR(36)"),
                    ("created_by", "VARCHAR(36)"),
                    ("visibility", "VARCHAR(24) NOT NULL DEFAULT 'workspace'"),
                ),
            ),
        ):
            existing = {
                row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()
            }
            for col_name, col_type in cols:
                if col_name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")


def init_db(database_url: str) -> None:
    """Create all tables (and SQLite FTS5 virtual tables when running on SQLite)."""
    from packages.core import models  # noqa: F401
    from packages.retrieval.fts5 import ensure_fts5_tables

    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
    _ensure_research_acl_columns(engine)
    ensure_fts5_tables(engine)


def dispose_engine(database_url: str | None = None) -> None:
    if database_url:
        eng = _engines.pop(database_url, None)
        _session_factories.pop(database_url, None)
        if eng:
            eng.dispose()
    else:
        for eng in _engines.values():
            eng.dispose()
        _engines.clear()
        _session_factories.clear()
