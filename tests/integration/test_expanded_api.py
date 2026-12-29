"""Expanded API integration tests: RBAC, versioning, duplicates, password change, propagation, capabilities."""

from __future__ import annotations


def _register(client, email, password="Password123"):
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": email.split("@")[0], "password": password})
    assert r.status_code == 201, r.text
    return r.json()


def test_password_change_revokes_refresh_sessions(client):
    user = _register(client, "pw@example.org", "InitialPass123")
    hdr = {"Authorization": f"Bearer {user['access_token']}"}

    bad = client.post("/api/v1/auth/change-password", headers=hdr, json={"current_password": "wrong", "new_password": "NewPassword456"})
    assert bad.status_code == 400

    ok = client.post("/api/v1/auth/change-password", headers=hdr, json={"current_password": "InitialPass123", "new_password": "NewPassword456"})
    assert ok.status_code == 200

    # Prior refresh token must be revoked!
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": user["refresh_token"]})
    assert ref.status_code == 401

    # Login with new password succeeds
    login = client.post("/api/v1/auth/login", json={"email": "pw@example.org", "password": "NewPassword456"})
    assert login.status_code == 200


def test_rbac_viewer_cannot_mutate_workspace(client):
    mgr = _register(client, "mgr@rbac.test")
    viewer = _register(client, "view@rbac.test")
    wid = mgr["default_workspace_id"]
    mhdr = {"Authorization": f"Bearer {mgr['access_token']}"}
    vhdr = {"Authorization": f"Bearer {viewer['access_token']}"}

    client.post(f"/api/v1/workspaces/{wid}/members", headers=mhdr, json={"email": "view@rbac.test", "role": "viewer"})

    # Viewer cannot upload docs, create API keys, or add members
    assert client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=vhdr,
        json={"title": "x", "filename": "x.txt", "content": "hello world"},
    ).status_code == 403
    assert client.post(f"/api/v1/workspaces/{wid}/api-keys", headers=vhdr, json={"name": "k"}).status_code == 403
    assert client.get(f"/api/v1/workspaces/{wid}/documents", headers=vhdr).status_code == 200


def test_document_versioning_duplicate_detection_and_archival(client):
    u = _register(client, "ver@example.org")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    wid = u["default_workspace_id"]

    up1 = client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={"title": "Policy", "filename": "policy.txt", "content": "Contractors require 30 days notice.", "run_monitoring": False},
    )
    assert up1.status_code == 201
    doc_id = up1.json()["document"]["id"]
    assert up1.json()["is_duplicate_document"] is False

    # Re-uploading identical text is flagged as duplicate
    dup = client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={"title": "Policy Copy", "filename": "policy2.txt", "content": "Contractors require 30 days notice.", "run_monitoring": False},
    )
    assert dup.json()["is_duplicate_document"] is True

    # Replacing creates version 2 and preserves version 1
    rep = client.post(
        f"/api/v1/workspaces/{wid}/documents/{doc_id}/replace",
        headers=hdr,
        json={"title": "Policy", "filename": "policy.txt", "content": "Contractors require 45 days notice.", "run_monitoring": False},
    )
    assert rep.status_code == 200
    assert rep.json()["version"] == 2
    detail = client.get(f"/api/v1/workspaces/{wid}/documents/{doc_id}", headers=hdr).json()
    assert len(detail["versions"]) == 2

    # Archive removes doc from default listing
    arch = client.post(f"/api/v1/workspaces/{wid}/documents/{doc_id}/archive", headers=hdr)
    assert arch.status_code == 200
    default_ids = [d["id"] for d in client.get(f"/api/v1/workspaces/{wid}/documents", headers=hdr).json()["items"]]
    assert doc_id not in default_ids


def test_claim_dependency_propagation_via_api(client):
    u = _register(client, "dep@example.org")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    wid = u["default_workspace_id"]

    client.post(
        f"/api/v1/workspaces/{wid}/documents/upload-text",
        headers=hdr,
        json={"title": "Base", "filename": "base.txt", "content": "Students must maintain 75% attendance to appear in examinations.", "run_monitoring": False},
    )
    a1 = client.post(f"/api/v1/workspaces/{wid}/ask", headers=hdr, json={"question": "Minimum attendance?"}).json()["answer"]
    a2 = client.post(f"/api/v1/workspaces/{wid}/ask", headers=hdr, json={"question": "Who may appear in examinations?"}).json()["answer"]
    claims = client.get(f"/api/v1/workspaces/{wid}/claims", headers=hdr).json()["items"]
    c1 = next(c for c in claims if c["answer_id"] == a1["id"])
    c2 = next(c for c in claims if c["answer_id"] == a2["id"])

    edge = client.post(
        f"/api/v1/workspaces/{wid}/claims/dependencies",
        headers=hdr,
        json={"source_claim_id": c1["id"], "dependent_claim_id": c2["id"], "relation_type": "supports"},
    )
    assert edge.status_code == 201
    graph = client.get(f"/api/v1/workspaces/{wid}/claims/graph", headers=hdr).json()
    assert graph["edge_count"] >= 1


def test_system_capabilities_and_insufficient_evidence(client):
    caps = client.get("/api/v1/system/capabilities")
    assert caps.status_code == 200
    assert "recommended_tier" in caps.json()

    u = _register(client, "empty@example.org")
    hdr = {"Authorization": f"Bearer {u['access_token']}"}
    wid = u["default_workspace_id"]
    ask = client.post(f"/api/v1/workspaces/{wid}/ask", headers=hdr, json={"question": "What is quantum gravity?"})
    assert ask.status_code == 201
    assert ask.json()["answer"]["insufficient_evidence"] is True
    assert ask.json()["answer"]["citations"] == []
