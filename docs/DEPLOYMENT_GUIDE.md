# Overturn — Deployment Guide

## Option A: Local Zero-Setup (Windows / Linux / macOS)
Run `uvicorn apps.api.main:app --host 127.0.0.1 --port 8000` with SQLite (`OVERTURN_DATABASE_URL=sqlite:///./data/overturn.db`) and `OVERTURN_MODE=lightweight_demo`.

## Option B: Docker Compose (PostgreSQL 16 + pgvector + Worker)
```bash
export POSTGRES_PASSWORD="strong_random_password"
export OVERTURN_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
docker compose up -d --build
```
Optional profiles:
- `--profile web` builds and serves the React + Vite SPA via Nginx on port `5173`.
- `--profile ollama` launches local Ollama on port `11434`.

## Backup & Restore
- **SQLite:** Stop writers and copy `data/overturn.db` (+ `-wal` / `-shm` if present).
- **PostgreSQL:** `pg_dump -U overturn overturn > backup.sql` / `psql -U overturn overturn < backup.sql`.

## Production Checklist
1. Generate a strong `OVERTURN_SECRET_KEY` (>= 48 bytes).
2. Restrict `OVERTURN_CORS_ORIGINS` to trusted origins.
3. Put TLS termination (Caddy/Nginx/reverse proxy) in front of FastAPI.
4. Use PostgreSQL + pgvector with automated backups and Redis/gateway rate limiting.
