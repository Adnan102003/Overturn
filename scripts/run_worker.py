"""Persistent DB-backed background worker loop for Overturn."""

from __future__ import annotations

import signal
import time

from apps.api.config import load_settings
from apps.api.services.worker import process_pending_jobs
from packages.core.adapters.factory import build_adapters
from packages.core.db import get_session_factory, init_db
from packages.core.logging_util import configure_logging, get_logger

logger = get_logger("overturn.worker")
_STOP = False


def _handle_signal(_sig, _frame) -> None:
    global _STOP
    _STOP = True


def main() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    settings = load_settings()
    configure_logging("INFO")
    init_db(settings.database_url)
    adapters = build_adapters(
        operating_mode=settings.operating_mode,
        embedding_dim=settings.embedding_dim,
        ollama_base_url=settings.ollama_base_url,
        ollama_llm_model=settings.ollama_llm_model,
    )
    factory = get_session_factory(settings.database_url)
    logger.info(f"Worker started (mode={adapters.operating_mode})")
    while not _STOP:
        with factory() as db:
            summary = process_pending_jobs(db, adapters, limit=10)
            db.commit()
            if summary["processed"] > 0:
                logger.info(f"Processed jobs: {summary}")
        time.sleep(2.0)
    logger.info("Worker stopped cleanly.")


if __name__ == "__main__":
    main()
