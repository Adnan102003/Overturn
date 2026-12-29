"""Unit tests covering parsing, chunking, claims, defeaters, verifier, graph, and metrics."""

from __future__ import annotations

import json
import zipfile
import io

from packages.claims.extractor import extract_claims_from_answer
from packages.claims.graph import propagate_impact
from packages.core.adapters.deterministic import HeuristicNLIAdapter, LocalHashEmbeddingAdapter
from packages.core.db import get_session_factory, init_db
from packages.core.enums import DefeaterType, Verdict
from packages.core.models import Answer, Claim, ClaimDependency, Document, Question, Workspace
from packages.defeaters.compiler import compile_defeaters_for_claim
from packages.ingestion.chunker import chunk_text
from packages.ingestion.parsers import parse_document_bytes
from packages.verifier.engine import verify_evidence_against_claim
from packages.verifier.reviser import compute_text_diff
from research.benchmarks.metrics import hypergeometric_zero_miss_upper_bound


def test_parsers_supported_formats():
    assert "hello" in parse_document_bytes("a.txt", b"hello world").text.lower()
    assert "title" in parse_document_bytes("a.md", b"# Title\nBody text").text.lower()
    assert "name: alice" in parse_document_bytes("a.csv", b"name,age\nalice,30").text.lower()
    assert "75%" in parse_document_bytes("a.json", json.dumps({"attendance": "75%"}).encode()).text
    html_res = parse_document_bytes("a.html", b"<html><script>evil()</script><p>Policy rule 30 days</p></html>")
    assert "Policy rule 30 days" in html_res.text
    assert "evil" not in html_res.text

    # Synthetic minimal DOCX zip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Medical exemption 65%.</w:t></w:r></w:p></w:body></w:document>',
        )
    assert "Medical exemption 65%." in parse_document_bytes("policy.docx", buf.getvalue()).text


def test_chunker_overlap_and_offsets():
    text = " ".join([f"Sentence number {i} describes a clear policy requirement." for i in range(40)])
    chunks = chunk_text(text, chunk_size=300, overlap=60)
    assert len(chunks) > 2
    assert chunks[0].char_start == 0
    assert chunks[-1].char_end == len(text)
    assert all(c.content_hash for c in chunks)


def test_claim_extraction_and_absence():
    claims = extract_claims_from_answer("Minimum attendance required is 75%. No vendor contract has an indemnity cap.")
    assert len(claims) >= 2
    assert any(c.value and "75" in c.value for c in claims)
    assert any(c.is_negated_or_absence for c in claims)


def test_defeater_compiler_generates_all_five_types():
    compiled = compile_defeaters_for_claim(
        claim_text="Students must maintain 75% attendance to appear in examinations.",
        entity="students",
        attribute="attendance",
        value="75%",
        scope="general",
    )
    types = {d.defeater_type for d in compiled}
    assert types == {t.value for t in DefeaterType}
    assert all(d.keywords and d.hypothetical_evidence and d.searchable_text for d in compiled)


def test_verifier_distinguishes_exception_override_unrelated_and_authority():
    nli = HeuristicNLIAdapter(operating_mode="deterministic_test")
    claim = "Students must maintain 75% attendance to appear in examinations."

    exc = verify_evidence_against_claim(
        claim,
        "Students with approved medical exemptions may appear in examinations with 65% attendance.",
        nli_adapter=nli,
        original_authority=0.8,
        new_authority=0.9,
    )
    assert exc.verdict == Verdict.NARROWS.value
    assert exc.defeater_type_matched == DefeaterType.EXCEPTION.value

    ovr = verify_evidence_against_claim(
        claim,
        "Updated regulation supersedes prior rule and now requires 80% attendance.",
        nli_adapter=nli,
        original_authority=0.8,
        new_authority=0.9,
    )
    assert ovr.verdict == Verdict.OVERTURNS.value

    unrel = verify_evidence_against_claim(
        claim,
        "The campus cafeteria will serve pumpkin soup on Wednesdays.",
        nli_adapter=nli,
    )
    assert unrel.verdict == Verdict.UNRELATED.value

    low_auth = verify_evidence_against_claim(
        claim,
        "Updated regulation supersedes prior rule and now requires 80% attendance.",
        nli_adapter=nli,
        original_authority=0.95,
        new_authority=0.30,
    )
    assert low_auth.verdict == Verdict.UNCERTAIN.value

    jur = verify_evidence_against_claim(
        claim,
        "Updated regulation supersedes prior rule and now requires 80% attendance.",
        nli_adapter=nli,
        original_jurisdiction="EU",
        new_jurisdiction="US",
    )
    assert jur.verdict == Verdict.UNCERTAIN.value


def test_dependency_graph_cycle_protection(tmp_path):
    url = f"sqlite:///{(tmp_path / 'graph.db').as_posix()}"
    init_db(url)
    with get_session_factory(url)() as db:
        ws = Workspace(name="g", slug="g-1")
        db.add(ws)
        db.flush()
        doc = Document(workspace_id=ws.id, title="d", filename="d.txt", content_hash="abc")
        q = Question(workspace_id=ws.id, text="q?")
        db.add_all([doc, q])
        db.flush()
        ans = Answer(workspace_id=ws.id, question_id=q.id, text="a", original_text="a")
        db.add(ans)
        db.flush()
        c1 = Claim(workspace_id=ws.id, answer_id=ans.id, text="claim 1")
        c2 = Claim(workspace_id=ws.id, answer_id=ans.id, text="claim 2")
        db.add_all([c1, c2])
        db.flush()
        # Create intentional cycle c1 -> c2 -> c1
        db.add(ClaimDependency(workspace_id=ws.id, source_claim_id=c1.id, dependent_claim_id=c2.id))
        db.add(ClaimDependency(workspace_id=ws.id, source_claim_id=c2.id, dependent_claim_id=c1.id))
        db.flush()

        impacts = propagate_impact(db, ws.id, c1, doc.id, Verdict.OVERTURNS.value, None, "test")
        assert len(impacts) == 2
        assert c1.state == "INVALIDATED"
        assert c2.state == "POTENTIALLY_STALE"


def test_diff_and_hypergeometric_bound():
    diff = compute_text_diff("75% attendance", "75% attendance, except 65% medical exemption")
    assert diff["added_chars"] > 0
    assert len(diff["unified_diff"]) > 0
    bound = hypergeometric_zero_miss_upper_bound(300, 0.95)
    assert 0.009 <= bound <= 0.011
