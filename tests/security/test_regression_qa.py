"""Regression tests for defects discovered during autonomous E2E & security QA."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from packages.core.adapters.deterministic import HeuristicNLIAdapter
from packages.ingestion.parsers import _parse_docx
from packages.security.sanitize import resolve_safe_storage_path
from packages.verifier.engine import verify_evidence_against_claim


def _register(client: TestClient, email: str, name: str, password: str = "StrongPass123!"):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": password},
    )
    assert r.status_code == 201, r.text
    d = r.json()
    return d["access_token"], d["default_workspace_id"], d["user"]["id"]


def test_confidential_alert_dismiss_and_answer_leak_blocked(client: TestClient):
    mgr_tok, ws_id, _ = _register(client, "mgr_reg@test.org", "Manager")
    an_tok, _, _ = _register(client, "an_reg@test.org", "Analyst")
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    an_hdr = {"Authorization": f"Bearer {an_tok}"}

    rm = client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=mgr_hdr,
        json={"email": "an_reg@test.org", "role": "analyst"},
    )
    assert rm.status_code == 201

    # Public doc + watched answer
    client.post(
        f"/api/v1/workspaces/{ws_id}/documents/upload-text",
        headers=mgr_hdr,
        json={
            "title": "Public Bonus Policy",
            "filename": "bonus.txt",
            "content": "Standard annual employee bonus cap is 10% of base salary.",
            "access_level": "workspace",
            "source_authority": 0.85,
            "run_monitoring": False,
        },
    )
    client.post(
        f"/api/v1/workspaces/{ws_id}/ask",
        headers=mgr_hdr,
        json={"question": "What is the standard annual employee bonus cap?", "watch_answer": True},
    )

    # Confidential doc + alert
    conf = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/upload-text",
        headers=mgr_hdr,
        json={
            "title": "Confidential Executive Memo",
            "filename": "secret.txt",
            "content": "OMEGA-SECRET executive bonus cap is revised to 45% of base salary, superseding the standard 10% bonus cap.",
            "access_level": "confidential",
            "source_authority": 0.95,
            "run_monitoring": True,
        },
    ).json()
    alert_ids = conf["monitoring"]["alert_ids"]
    assert len(alert_ids) >= 1

    # BUG-01 regression: Analyst MUST receive 403 when trying to dismiss a confidential doc's alert
    r_dis = client.post(f"/api/v1/workspaces/{ws_id}/alerts/{alert_ids[0]}/dismiss", headers=an_hdr)
    assert r_dis.status_code == 403, f"Expected 403, got {r_dis.status_code}"

    # BUG-05 regression: Answer citing a confidential doc must be hidden from Analyst
    conf_ask = client.post(
        f"/api/v1/workspaces/{ws_id}/ask",
        headers=mgr_hdr,
        json={"question": "What is the OMEGA-SECRET executive bonus cap?", "watch_answer": False},
    ).json()["answer"]
    an_answers = client.get(f"/api/v1/workspaces/{ws_id}/answers", headers=an_hdr).json()["items"]
    assert not any(a["id"] == conf_ask["id"] for a in an_answers)
    r_det = client.get(f"/api/v1/workspaces/{ws_id}/answers/{conf_ask['id']}", headers=an_hdr)
    assert r_det.status_code == 403


def test_path_traversal_prefix_collision_blocked(tmp_path: Path):
    base = tmp_path / "uploads"
    base.mkdir()
    try:
        resolve_safe_storage_path(str(base), "../uploads_evil", "doc1", "file.txt")
        raise AssertionError("Expected ValueError for sibling prefix collision traversal")
    except ValueError:
        pass


def test_replace_document_validates_extension_and_empty(client: TestClient):
    tok, ws_id, _ = _register(client, "rep@test.org", "Replacer")
    hdr = {"Authorization": f"Bearer {tok}"}
    created = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/upload-text",
        headers=hdr,
        json={"title": "Policy", "filename": "policy.txt", "content": "Original policy text.", "run_monitoring": False},
    ).json()
    doc_id = created["document"]["id"]

    r_exe = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/replace",
        headers=hdr,
        json={"title": "Evil", "filename": "evil.exe", "content": "MZ...", "run_monitoring": False},
    )
    assert r_exe.status_code == 400

    r_empty = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/{doc_id}/replace",
        headers=hdr,
        json={"title": "Empty", "filename": "policy.txt", "content": "", "run_monitoring": False},
    )
    assert r_empty.status_code == 400


def test_docx_oversized_xml_rejected_safely():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 21 MB of compressible XML spaces -> tiny zip, huge uncompressed XML
        big_xml = (
            "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'><w:body>"
            + (" " * (21 * 1024 * 1024))
            + "</w:body></w:document>"
        )
        zf.writestr("word/document.xml", big_xml)
    parsed = _parse_docx(buf.getvalue())
    assert any("safe extraction limit" in w for w in parsed.warnings)


def test_verifier_disjoint_cohort_id_and_generic_modal_false_positive():
    nli = HeuristicNLIAdapter()

    # BUG-06: COHORT-101 vs COHORT-999 must be UNRELATED
    out_cohort = verify_evidence_against_claim(
        claim_text="Students in COHORT-101 must maintain 75% attendance for exams.",
        evidence_text="Students in COHORT-999 only need 50% attendance under a revised policy.",
        nli_adapter=nli,
    )
    assert out_cohort.verdict == "UNRELATED", f"Got {out_cohort.verdict}: {out_cohort.explanation}"

    # BUG-07: Medical attendance exemption must NOT match contractor 30-day notice via generic 'must'/'requirement'
    out_cross = verify_evidence_against_claim(
        claim_text="Contractors must receive 30 days written notice prior to termination.",
        evidence_text="Synthetic Registrar Circular (ILLUSTRATIVE DEMO): Students with approved medical exemptions may appear in examinations with 65% attendance, notwithstanding the standard attendance requirement.",
        nli_adapter=nli,
    )
    assert out_cross.verdict == "UNRELATED", f"Got {out_cross.verdict}: {out_cross.explanation}"
