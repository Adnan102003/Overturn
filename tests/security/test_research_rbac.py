"""Regression tests for Research API authentication, RBAC, workspace isolation, and rate limiting."""

from __future__ import annotations

from fastapi.testclient import TestClient

from apps.api.routers import research as research_router


def _register(client: TestClient, email: str, name: str, password: str = "StrongPass123!"):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": password},
    )
    assert r.status_code == 201, r.text
    d = r.json()
    return d["access_token"], d["default_workspace_id"], d["user"]["id"]


def test_research_api_requires_auth_and_enforces_rbac_and_isolation(client: TestClient):
    research_router._research_rate_limiter.reset()

    # 1. Unauthenticated blocked
    assert client.get("/api/v1/research/datasets").status_code == 401
    assert client.get("/api/v1/research/experiments").status_code == 401
    assert client.post("/api/v1/research/experiments/run", json={}).status_code == 401
    assert client.post("/api/v1/research/ablations/run").status_code == 401

    # 2. Setup manager (owner of ws1), analyst (member of ws1), viewer (member of ws1), outsider (ws2)
    mgr_tok, ws1, _ = _register(client, "r_mgr@test.org", "Mgr")
    an_tok, _, _ = _register(client, "r_an@test.org", "Analyst")
    vw_tok, _, _ = _register(client, "r_vw@test.org", "Viewer")
    out_tok, ws2, _ = _register(client, "r_out@test.org", "Outsider")
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    an_hdr = {"Authorization": f"Bearer {an_tok}"}
    vw_hdr = {"Authorization": f"Bearer {vw_tok}"}
    out_hdr = {"Authorization": f"Bearer {out_tok}"}

    client.post(f"/api/v1/workspaces/{ws1}/members", headers=mgr_hdr, json={"email": "r_an@test.org", "role": "analyst"})
    client.post(f"/api/v1/workspaces/{ws1}/members", headers=mgr_hdr, json={"email": "r_vw@test.org", "role": "viewer"})

    # 3. Viewer CANNOT run experiments or ablations
    assert client.post(
        "/api/v1/research/experiments/run",
        headers=vw_hdr,
        json={"dataset_name": "vw_blocked", "smoke": True, "workspace_id": ws1},
    ).status_code == 403
    assert client.post(
        f"/api/v1/research/ablations/run?workspace_id={ws1}",
        headers=vw_hdr,
    ).status_code == 403

    # 4. Analyst CANNOT publish globally or run full 2,000-doc benchmark
    assert client.post(
        "/api/v1/research/experiments/run",
        headers=an_hdr,
        json={"dataset_name": "pub_esc", "smoke": True, "workspace_id": ws1, "visibility": "public"},
    ).status_code == 403
    assert client.post(
        "/api/v1/research/experiments/run",
        headers=an_hdr,
        json={"dataset_name": "full_dos", "smoke": False, "workspace_id": ws1},
    ).status_code == 403

    # 5. Path traversal dataset_name rejected
    assert client.post(
        "/api/v1/research/experiments/run",
        headers=mgr_hdr,
        json={"dataset_name": "../../evil", "smoke": True, "workspace_id": ws1},
    ).status_code == 400

    # 6. Cross-workspace run blocked
    assert client.post(
        "/api/v1/research/experiments/run",
        headers=mgr_hdr,
        json={"dataset_name": "cross_ws_test", "smoke": True, "workspace_id": ws2},
    ).status_code == 403

    # 7. Manager runs valid workspace-scoped smoke experiment
    run = client.post(
        "/api/v1/research/experiments/run",
        headers=mgr_hdr,
        json={"dataset_name": "ws1_smoke_acl", "smoke": True, "workspace_id": ws1, "visibility": "workspace"},
    )
    assert run.status_code == 200, run.text
    exp_id = run.json()["experiment_id"]

    # 8. Outsider CANNOT see or delete ws1's workspace experiment or query ws1
    assert client.get(f"/api/v1/research/experiments/{exp_id}", headers=out_hdr).status_code == 403
    assert client.get(f"/api/v1/research/experiments?workspace_id={ws1}", headers=out_hdr).status_code == 403
    assert client.delete(f"/api/v1/research/experiments/{exp_id}", headers=out_hdr).status_code == 403
    out_exps = client.get("/api/v1/research/experiments", headers=out_hdr).json()["items"]
    assert not any(x["id"] == exp_id for x in out_exps)

    # 9. Analyst (member of ws1) CAN read ws1 experiment, CANNOT delete manager's experiment
    assert client.get(f"/api/v1/research/experiments/{exp_id}", headers=an_hdr).status_code == 200
    assert client.delete(f"/api/v1/research/experiments/{exp_id}", headers=an_hdr).status_code == 403

    # 10. Owner (manager) CAN delete own experiment
    assert client.delete(f"/api/v1/research/experiments/{exp_id}", headers=mgr_hdr).status_code == 200


def test_research_api_rate_limit(client: TestClient, monkeypatch):
    research_router._research_rate_limiter.reset()
    tok, ws1, uid = _register(client, "r_rl@test.org", "RateLimitUser")
    hdr = {"Authorization": f"Bearer {tok}"}

    # Verify sliding-window rate limiter enforces 5 runs/min strictly without waiting 78s
    for _ in range(5):
        allowed, _ = research_router._research_rate_limiter.allow(f"research_run:{uid}", limit=5, window_seconds=60.0)
        assert allowed is True

    r = client.post(
        "/api/v1/research/experiments/run",
        headers=hdr,
        json={"dataset_name": "rl_ds_blocked", "smoke": True, "workspace_id": ws1},
    )
    assert r.status_code == 429, f"Expected 429 rate limit, got {r.status_code}"
    research_router._research_rate_limiter.reset()
