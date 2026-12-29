# Overturn — Administrator Guide

- **Create Admin Account:** Run `.\.venv\Scripts\python.exe -m scripts.create_admin --email you@org.com --name "Admin"` (prompts securely; or use `OVERTURN_ADMIN_PASSWORD` env var).
- **Manage Users & Roles:** `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`.
- **Monitor & Retry Jobs:** Visit **Background Jobs** or `POST /api/v1/admin/jobs/process` / `POST /api/v1/admin/jobs/{id}/retry`.
- **Inspect Audit Logs:** Visit **Audit Logs** (`GET /api/v1/admin/audit-logs`). All secret fields are redacted.
- **Health & Readiness:** `GET /api/v1/health` (active operating mode & fallback reason), `GET /api/v1/ready` (DB connectivity).
- **Settings & Telemetry:** `GET /api/v1/admin/settings` and `GET /api/v1/admin/stats`.
