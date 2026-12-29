"""Environment-based application configuration."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(env_path: Path = Path(".env")) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


def _get_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _get_int(name: str, default: int) -> int:
    val = os.environ.get(name)
    try:
        return int(val) if val is not None else default
    except ValueError:
        return default


def _get_float(name: str, default: float) -> float:
    val = os.environ.get(name)
    try:
        return float(val) if val is not None else default
    except ValueError:
        return default


@dataclass
class Settings:
    app_name: str = "Overturn"
    env: str = "development"
    debug: bool = False
    operating_mode: str = "lightweight_demo"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )
    secret_key: str = ""
    access_token_minutes: int = 60
    refresh_token_days: int = 7
    rate_limit_per_minute: int = 240
    alert_rate_limit_per_doc: int = 50

    database_url: str = "sqlite:///./data/overturn.db"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 25

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_llm_model: str = "llama3.2:3b"
    ollama_timeout_seconds: float = 60.0
    embedding_provider: str = "local_hash_tfidf"
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384

    chunk_size: int = 700
    chunk_overlap: int = 120
    retrieval_top_k: int = 6
    reverse_budget_per_chunk: int = 15
    non_hit_audit_rate: float = 0.05
    max_propagation_depth: int = 5


_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


def load_settings() -> Settings:
    _load_dotenv()
    cors_raw = os.environ.get(
        "OVERTURN_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
    )
    secret = os.environ.get("OVERTURN_SECRET_KEY", "").strip()
    if not secret or secret.startswith("CHANGE_ME"):
        secret = _DEV_EPHEMERAL_SECRET

    return Settings(
        app_name=os.environ.get("OVERTURN_APP_NAME", "Overturn"),
        env=os.environ.get("OVERTURN_ENV", "development"),
        debug=_get_bool("OVERTURN_DEBUG", False),
        operating_mode=os.environ.get("OVERTURN_MODE", "lightweight_demo"),
        api_host=os.environ.get("OVERTURN_API_HOST", "127.0.0.1"),
        api_port=_get_int("OVERTURN_API_PORT", 8000),
        cors_origins=[o.strip() for o in cors_raw.split(",") if o.strip()],
        secret_key=secret,
        access_token_minutes=_get_int("OVERTURN_ACCESS_TOKEN_MINUTES", 60),
        refresh_token_days=_get_int("OVERTURN_REFRESH_TOKEN_DAYS", 7),
        rate_limit_per_minute=_get_int("OVERTURN_RATE_LIMIT_PER_MINUTE", 240),
        alert_rate_limit_per_doc=_get_int("OVERTURN_ALERT_RATE_LIMIT_PER_DOC", 50),
        database_url=os.environ.get("OVERTURN_DATABASE_URL", "sqlite:///./data/overturn.db"),
        upload_dir=os.environ.get("OVERTURN_UPLOAD_DIR", "./data/uploads"),
        max_upload_mb=_get_int("OVERTURN_MAX_UPLOAD_MB", 25),
        ollama_base_url=os.environ.get("OVERTURN_OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_llm_model=os.environ.get("OVERTURN_OLLAMA_LLM_MODEL", "llama3.2:3b"),
        ollama_timeout_seconds=_get_float("OVERTURN_OLLAMA_TIMEOUT_SECONDS", 60.0),
        embedding_provider=os.environ.get("OVERTURN_EMBEDDING_PROVIDER", "local_hash_tfidf"),
        embedding_model=os.environ.get("OVERTURN_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        embedding_dim=_get_int("OVERTURN_EMBEDDING_DIM", 384),
        chunk_size=_get_int("OVERTURN_CHUNK_SIZE", 700),
        chunk_overlap=_get_int("OVERTURN_CHUNK_OVERLAP", 120),
        retrieval_top_k=_get_int("OVERTURN_RETRIEVAL_TOP_K", 6),
        reverse_budget_per_chunk=_get_int("OVERTURN_REVERSE_BUDGET_PER_CHUNK", 15),
        non_hit_audit_rate=_get_float("OVERTURN_NON_HIT_AUDIT_RATE", 0.05),
        max_propagation_depth=_get_int("OVERTURN_MAX_PROPAGATION_DEPTH", 5),
    )
