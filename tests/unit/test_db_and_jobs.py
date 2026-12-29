"""Database integrity, background jobs, capability detection, and verifier v2 unit tests."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from apps.api.services.worker import enqueue_job, execute_job
from packages.core.adapters.deterministic import HeuristicNLIAdapter
from packages.core.adapters.factory import build_adapters
from packages.core.capabilities import detect_capabilities
from packages.core.db import dispose_engine, get_session_factory, init_db
from packages.core.enums import JobStatus, Verdict
from packages.core.models import Alert, Answer, Claim, Document, Question, Workspace
from packages.ingestion.parsers import parse_document_bytes
from packages.verifier.engine import verify_evidence_against_claim
from research.datasets.challenge import generate_challenge_benchmark


def test_sqlite_foreign_keys_and_unique_constraints(tmp_path):
    url = f"sqlite:///{(tmp_path / 'fk.db').as_posix()}"
    init_db(url)
    try:
        with get_session_factory(url)() as db:
            # Foreign key violation must fail (PRAGMA foreign_keys=ON)
            db.add(Document(workspace_id="nonexistent-ws", title="x", filename="x.txt", content_hash="h"))
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()

            ws = Workspace(name="w", slug="w-fk")
            db.add(ws)
            db.flush()
            doc = Document(workspace_id=ws.id, title="d", filename="d.txt", content_hash="h1")
            q = Question(workspace_id=ws.id, text="q?")
            db.add_all([doc, q])
            db.flush()
            ans = Answer(workspace_id=ws.id, question_id=q.id, text="a", original_text="a")
            db.add(ans)
            db.flush()
            cl = Claim(workspace_id=ws.id, answer_id=ans.id, text="c")
            db.add(cl)
            db.flush()

            # Alert deduplication unique constraint
            db.add(Alert(workspace_id=ws.id, answer_id=ans.id, claim_id=cl.id, document_id=doc.id, dedup_key="DUP1", title="t", verdict="NARROWS"))
            db.flush()
            db.add(Alert(workspace_id=ws.id, answer_id=ans.id, claim_id=cl.id, document_id=doc.id, dedup_key="DUP1", title="t2", verdict="NARROWS"))
            with pytest.raises(IntegrityError):
                db.flush()
    finally:
        dispose_engine(url)


def test_background_job_idempotency_retry_and_dead_letter(tmp_path):
    url = f"sqlite:///{(tmp_path / 'jobs.db').as_posix()}"
    init_db(url)
    adapters = build_adapters(operating_mode="deterministic_test")
    try:
        with get_session_factory(url)() as db:
            j1 = enqueue_job(db, "unknown_job", {}, idempotency_key="idem-job-1", max_attempts=2)
            j2 = enqueue_job(db, "unknown_job", {}, idempotency_key="idem-job-1", max_attempts=2)
            assert j1.id == j2.id

            execute_job(db, j1, adapters)
            assert j1.status == JobStatus.FAILED.value
            assert j1.attempts == 1

            execute_job(db, j1, adapters)
            assert j1.status == JobStatus.DEAD_LETTER.value
            assert j1.attempts == 2
    finally:
        dispose_engine(url)


def test_verifier_v2_multisentence_units_and_no_change_filter():
    nli = HeuristicNLIAdapter(operating_mode="deterministic_test")

    # Multi-sentence circular with boilerplate first sentence
    multi = verify_evidence_against_claim(
        "Customer data deletion requests must be completed within 30 days.",
        "Quarterly office housekeeping updates are posted on Friday. Notwithstanding general erasure timelines, accounts under subpoena are exempt from deletion until litigation concludes.",
        nli_adapter=nli,
    )
    assert multi.verdict == Verdict.NARROWS.value

    # Hard negative explicitly stating nothing changed
    unchanged = verify_evidence_against_claim(
        "Staff may work remotely 2 days per week.",
        "Training FAQ: Informational reminder reviewing existing guidance. No policy rule changed; 2 days remains documented.",
        nli_adapter=nli,
    )
    assert unchanged.verdict == Verdict.UNRELATED.value

    # Currency unit normalization ($5,000 vs USD 10000)
    curr = verify_evidence_against_claim(
        "Purchases above $5,000 require director approval.",
        "Delegation policy is revised and now requires director approval above USD 10000.",
        nli_adapter=nli,
    )
    assert curr.verdict == Verdict.OVERTURNS.value


def test_unsupported_file_type_raises():
    with pytest.raises(ValueError, match="Unsupported file extension"):
        parse_document_bytes("binary.xyz", b"\x00\x01")


def test_machine_capabilities_probe():
    caps = detect_capabilities("http://127.0.0.1:1")  # guaranteed unreachable port
    assert caps.ram_total_gb >= 0
    assert caps.cpu_cores >= 1
    assert caps.recommended_tier in {
        "cpu_deterministic_lightweight",
        "tiny_quantized_ollama_1b",
        "small_ollama_3b",
        "standard_ollama_8b",
    }
    assert caps.ollama_reachable is False


def test_challenge_benchmark_v2_integrity():
    b = generate_challenge_benchmark()
    assert b.source_type == "synthetic_challenge"
    assert b.human_validated is False
    assert b.is_frozen is True
    assert len(b.qa_items) == 10
    assert sum(1 for q in b.qa_items if q.is_indirect) >= 8
    cats = {q.category for q in b.qa_items}
    assert {"EXCEPTION", "SCOPE_CHANGE", "NEW_LIST_MEMBER", "COUNTEREXAMPLE", "NEW_VALUE", "CONFLICTING_AUTHORITY", "JURISDICTION_CONFLICT"}.issubset(cats)
