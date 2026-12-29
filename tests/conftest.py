"""Pytest fixtures providing isolated temp SQLite database and deterministic TestClient."""

from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from apps.api.config import Settings
from apps.api.main import create_app
from packages.core.db import dispose_engine
from packages.security.rate_limit import global_rate_limiter


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_overturn.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    upload_dir = tmp_path / "uploads"
    settings = Settings(
        env="test",
        operating_mode="deterministic_test",
        secret_key="test_secret_key_for_pytest_only_at_least_32_characters_long",
        database_url=db_url,
        upload_dir=str(upload_dir),
        rate_limit_per_minute=1000,
    )
    global_rate_limiter.reset()
    app = create_app(settings)
    with TestClient(app) as c:
        yield c
    dispose_engine(db_url)
