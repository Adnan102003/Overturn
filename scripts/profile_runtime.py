"""Measure actual OS Process RSS, Peak Working Set, latency, and SQLite FTS5 status."""

from __future__ import annotations

import json
import pathlib
import tempfile
import time

from fastapi.testclient import TestClient

from apps.api.config import Settings
from apps.api.main import create_app
from packages.core.db import dispose_engine
from packages.core.memory import get_process_memory_mb


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        db = pathlib.Path(td) / "profile.db"
        db_url = f"sqlite:///{db.as_posix()}"
        t0 = time.perf_counter()
        app = create_app(
            Settings(
                operating_mode="lightweight_demo",
                database_url=db_url,
                upload_dir=td,
            )
        )
        try:
            with TestClient(app) as client:
                startup_ms = round((time.perf_counter() - t0) * 1000, 1)
                mem_idle = get_process_memory_mb()

                t_h = time.perf_counter()
                health = client.get("/api/v1/health").json()
                health_ms = round((time.perf_counter() - t_h) * 1000, 2)

                t_r = time.perf_counter()
                ready = client.get("/api/v1/ready").json()
                ready_ms = round((time.perf_counter() - t_r) * 1000, 2)

                caps = client.get("/api/v1/system/capabilities").json()
                reg = client.post(
                    "/api/v1/auth/register",
                    json={"email": "prof@example.org", "full_name": "Profiler", "password": "Password123"},
                ).json()
                hdr = {"Authorization": f"Bearer {reg['access_token']}"}
                wid = reg["default_workspace_id"]

                t_demo = time.perf_counter()
                demo = client.post(f"/api/v1/workspaces/{wid}/demo/seed", headers=hdr).json()
                demo_ms = round((time.perf_counter() - t_demo) * 1000, 1)
                mem_after_demo = get_process_memory_mb()

                t_ui = time.perf_counter()
                ui = client.get("/")
                ui_ms = round((time.perf_counter() - t_ui) * 1000, 2)

                report = {
                    "startup_ms": startup_ms,
                    "health_ms": health_ms,
                    "ready_ms": ready_ms,
                    "root_ui_status": ui.status_code,
                    "root_ui_bytes": len(ui.text),
                    "root_ui_ms": ui_ms,
                    "demo_e2e_ms": demo_ms,
                    "demo_defeaters_compiled": demo.get("defeaters_compiled"),
                    "database_backend": health.get("database_backend"),
                    "ready_status": ready.get("status"),
                    "idle_memory": mem_idle,
                    "after_demo_memory": mem_after_demo,
                    "onnx": caps.get("onnx"),
                    "recommended_tier": caps.get("recommended_tier"),
                    "host_ram_free_gb": caps.get("ram_free_gb"),
                    "host_ram_total_gb": caps.get("ram_total_gb"),
                }
                print(json.dumps(report, indent=2))
        finally:
            dispose_engine(db_url)


if __name__ == "__main__":
    main()
