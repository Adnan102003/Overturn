"""SQLite FTS5 virtual-table indexer and BM25 search for ultra-lightweight local retrieval."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

_FTS_QUERY_CLEAN_RE = re.compile(r"[^a-zA-Z0-9\s]+")


def is_sqlite_engine(engine: Engine) -> bool:
    return engine.dialect.name == "sqlite"


def ensure_fts5_tables(engine: Engine) -> bool:
    """Create SQLite FTS5 virtual tables for chunks and defeaters if SQLite FTS5 is available."""
    if not is_sqlite_engine(engine):
        return False
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                        chunk_id UNINDEXED,
                        workspace_id UNINDEXED,
                        document_id UNINDEXED,
                        content,
                        tokenize='porter unicode61'
                    )
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS defeaters_fts USING fts5(
                        defeater_id UNINDEXED,
                        workspace_id UNINDEXED,
                        claim_id UNINDEXED,
                        defeater_type UNINDEXED,
                        searchable,
                        tokenize='porter unicode61'
                    )
                    """
                )
            )
        return True
    except Exception:
        return False


def _to_fts_query(raw_query: str, max_terms: int = 16) -> str:
    cleaned = _FTS_QUERY_CLEAN_RE.sub(" ", (raw_query or "").lower())
    terms = [t for t in cleaned.split() if len(t) > 1][:max_terms]
    if not terms:
        return ""
    return " OR ".join(f'"{t}"' for t in terms)


def index_chunk_fts(db: Session, chunk_id: str, workspace_id: str, document_id: str, content: str) -> None:
    if db.bind is None or db.bind.dialect.name != "sqlite":
        return
    try:
        db.execute(text("DELETE FROM chunks_fts WHERE chunk_id = :cid"), {"cid": chunk_id})
        db.execute(
            text(
                "INSERT INTO chunks_fts(chunk_id, workspace_id, document_id, content) "
                "VALUES (:cid, :wid, :did, :content)"
            ),
            {"cid": chunk_id, "wid": workspace_id, "did": document_id, "content": content},
        )
    except Exception:
        pass


def index_defeater_fts(
    db: Session,
    defeater_id: str,
    workspace_id: str,
    claim_id: str,
    defeater_type: str,
    searchable: str,
) -> None:
    if db.bind is None or db.bind.dialect.name != "sqlite":
        return
    try:
        db.execute(text("DELETE FROM defeaters_fts WHERE defeater_id = :did"), {"did": defeater_id})
        db.execute(
            text(
                "INSERT INTO defeaters_fts(defeater_id, workspace_id, claim_id, defeater_type, searchable) "
                "VALUES (:did, :wid, :cid, :dt, :searchable)"
            ),
            {
                "did": defeater_id,
                "wid": workspace_id,
                "cid": claim_id,
                "dt": defeater_type,
                "searchable": searchable,
            },
        )
    except Exception:
        pass


def search_chunks_fts(db: Session, workspace_id: str, query: str, limit: int = 20) -> list[dict[str, Any]]:
    if db.bind is None or db.bind.dialect.name != "sqlite":
        return []
    fts_q = _to_fts_query(query)
    if not fts_q:
        return []
    try:
        rows = db.execute(
            text(
                """
                SELECT chunk_id, document_id, -bm25(chunks_fts) AS score
                FROM chunks_fts
                WHERE workspace_id = :wid AND chunks_fts MATCH :q
                ORDER BY bm25(chunks_fts)
                LIMIT :lim
                """
            ),
            {"wid": workspace_id, "q": fts_q, "lim": limit},
        ).all()
        return [{"chunk_id": r[0], "document_id": r[1], "bm25_fts5_score": float(r[2])} for r in rows]
    except Exception:
        return []


def search_defeaters_fts(db: Session, workspace_id: str, query: str, limit: int = 40) -> list[dict[str, Any]]:
    if db.bind is None or db.bind.dialect.name != "sqlite":
        return []
    fts_q = _to_fts_query(query)
    if not fts_q:
        return []
    try:
        rows = db.execute(
            text(
                """
                SELECT defeater_id, claim_id, defeater_type, -bm25(defeaters_fts) AS score
                FROM defeaters_fts
                WHERE workspace_id = :wid AND defeaters_fts MATCH :q
                ORDER BY bm25(defeaters_fts)
                LIMIT :lim
                """
            ),
            {"wid": workspace_id, "q": fts_q, "lim": limit},
        ).all()
        return [
            {"defeater_id": r[0], "claim_id": r[1], "defeater_type": r[2], "bm25_fts5_score": float(r[3])}
            for r in rows
        ]
    except Exception:
        return []
