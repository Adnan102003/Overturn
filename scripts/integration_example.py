"""Documented Python integration example for external RAG applications.

Usage:
  1. Start Overturn API: uvicorn apps.api.main:app --port 8000
  2. Create a workspace API key in the UI or via POST /api/v1/workspaces/{id}/api-keys
  3. Set OVERTURN_API_KEY and run: python scripts/integration_example.py
"""

from __future__ import annotations

import os
import httpx

BASE_URL = os.environ.get("OVERTURN_BASE_URL", "http://127.0.0.1:8000")
API_KEY = os.environ.get("OVERTURN_API_KEY", "")


def main() -> None:
    if not API_KEY:
        print("Set OVERTURN_API_KEY=ovt_... to execute against a live Overturn server.")
        return
    headers = {"X-API-Key": API_KEY}
    with httpx.Client(base_url=BASE_URL, headers=headers, timeout=15.0) as client:
        # 1. Register a historical answer from your existing RAG app
        reg = client.post(
            "/api/v1/integrations/answers",
            headers={"Idempotency-Key": "example-ans-001"},
            json={
                "question": "How much notice must a contractor receive before termination?",
                "answer": "Contractors must receive 30 days written notice before termination.",
                "external_ref_id": "ticket-42",
                "source_system": "acme_rag",
            },
        )
        reg.raise_for_status()
        print("Registered answer:", reg.json())

        # 2. Push a newly ingested policy update event
        evt = client.post(
            "/api/v1/integrations/events/document-updated",
            json={
                "title": "Finance Circular (Grant-Funded Contracts)",
                "filename": "grant_circular.txt",
                "content": "Grant-funded contractor engagements may be ended on 7 days' notice when sponsor funding ends.",
                "source_authority": 0.9,
            },
        )
        evt.raise_for_status()
        print("Document update result:", evt.json())

        # 3. Fetch resulting invalidation alerts
        alerts = client.get("/api/v1/integrations/alerts")
        alerts.raise_for_status()
        print("Alerts:", alerts.json())


if __name__ == "__main__":
    main()
