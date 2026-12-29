"""End-to-end API integration tests covering Overturn's complete workflow."""

from __future__ import annotations


def _register_and_get_ctx(client, email="analyst@example.org", password="Password123"):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test Analyst", "password": password},
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "refresh_token": data["refresh_token"],
        "workspace_id": data["default_workspace_id"],
        "user": data["user"],
    }


def test_full_overturn_lifecycle(client):
    # Health check
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["operating_mode"] == "deterministic_test"

    ctx = _register_and_get_ctx(client)
    hdr = ctx["headers"]
    wid = ctx["workspace_id"]

    # 1. Refresh token rotation
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": ctx["refresh_token"]})
    assert ref.status_code == 200
    old_ref_retry = client.post("/api/v1/auth/refresh", json={"refresh_token": ctx["refresh_token"]})
    assert old_ref_retry.status_code == 401

    # 2. Upload original attendance policy
    up1 = client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={
            "title": "Academic Attendance Policy",
            "filename": "attendance.txt",
            "content": "Students must maintain 75% attendance to appear in examinations.",
            "source_authority": 0.85,
            "run_monitoring": False,
        },
    )
    assert up1.status_code == 201, up1.text

    # 3. Ask AI -> cites policy, extracts claims, compiles typed defeaters
    ask = client.post(
        f"/api/v1/workspaces/{wid}/ask",
        headers=hdr,
        json={"question": "What is the minimum attendance required to appear in examinations?"},
    )
    assert ask.status_code == 201, ask.text
    ans = ask.json()["answer"]
    assert "75%" in ans["text"]
    assert len(ans["citations"]) >= 1
    assert ans["claims_extracted"] >= 1
    assert ans["defeaters_compiled"] >= 5

    # 4. Upload NEW exception circular (original doc untouched!) -> triggers alert
    up2 = client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={
            "title": "Medical Exemption Circular",
            "filename": "medical_exemption.txt",
            "content": "Students with approved medical exemptions may appear in examinations with 65% attendance.",
            "source_authority": 0.90,
            "run_monitoring": True,
        },
    )
    assert up2.status_code == 201, up2.text
    assert up2.json()["monitoring"]["alerts_created"] >= 1

    # 5. Upload UNRELATED bulletin -> 0 false alerts
    up3 = client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={
            "title": "Cafeteria Menu",
            "filename": "cafeteria.txt",
            "content": "The campus cafeteria will serve roasted pumpkin soup every Wednesday.",
            "source_authority": 0.40,
            "run_monitoring": True,
        },
    )
    assert up3.status_code == 201
    assert up3.json()["monitoring"]["alerts_created"] == 0

    # 6. Alert inbox has the medical exemption alert + proposed revision
    alerts = client.get(f"/api/v1/workspaces/{wid}/alerts", headers=hdr)
    assert alerts.status_code == 200
    items = alerts.json()["items"]
    assert len(items) >= 1
    al = items[0]
    assert al["verdict"] == "NARROWS"
    assert al["proposed_revision_text"]

    # 7. Propose & approve revision while preserving original_text history
    rev = client.post(
        f"/api/v1/workspaces/{wid}/answers/{ans['id']}/revisions",
        headers=hdr,
        json={"revised_text": al["proposed_revision_text"], "change_reason": "Add medical exemption", "alert_id": al["id"]},
    )
    assert rev.status_code == 201
    app_rev = client.post(
        f"/api/v1/workspaces/{wid}/answers/{ans['id']}/revisions/{rev.json()['id']}/approve",
        headers=hdr,
    )
    assert app_rev.status_code == 200
    detail = client.get(f"/api/v1/workspaces/{wid}/answers/{ans['id']}", headers=hdr).json()
    assert len(detail["versions"]) == 2
    assert "75%" in detail["answer"]["original_text"]
    assert "65%" in detail["answer"]["text"]


def test_integration_api_and_idempotency(client):
    ctx = _register_and_get_ctx(client, email="manager@example.org")
    hdr = ctx["headers"]
    wid = ctx["workspace_id"]

    key_resp = client.post(f"/api/v1/workspaces/{wid}/api-keys", headers=hdr, json={"name": "External RAG"})
    assert key_resp.status_code == 201
    api_key = key_resp.json()["api_key"]
    khdr = {"X-API-Key": api_key, "Idempotency-Key": "idem-123"}

    r1 = client.post(
        "/api/v1/integrations/answers",
        headers=khdr,
        json={
            "question": "How much notice must a contractor receive?",
            "answer": "Contractors must receive 30 days written notice.",
            "external_ref_id": "ext-99",
        },
    )
    assert r1.status_code == 201
    # Replay with same idempotency key returns identical response
    r2 = client.post(
        "/api/v1/integrations/answers",
        headers=khdr,
        json={
            "question": "How much notice must a contractor receive?",
            "answer": "Contractors must receive 30 days written notice.",
            "external_ref_id": "ext-99",
        },
    )
    assert r2.json()["answer_id"] == r1.json()["answer_id"]

    evt = client.post(
        "/api/v1/integrations/events/document-updated",
        headers={"X-API-Key": api_key},
        json={
            "title": "Grant Circular",
            "content": "Grant-funded contractor engagements may be ended on 7 days' notice as an exception.",
        },
    )
    assert evt.status_code == 201
    assert evt.json()["alerts_created"] >= 1
    alerts = client.get("/api/v1/integrations/alerts", headers={"X-API-Key": api_key})
    assert len(alerts.json()["items"]) >= 1
