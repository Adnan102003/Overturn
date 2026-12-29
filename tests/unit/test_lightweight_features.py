"""Tests for ultra-lightweight CPU-first features: SQLite FTS5, OS RSS, LazyModelSlot, adaptive verifier, challenge v3."""

from __future__ import annotations

from packages.core.adapters.base import AdapterMetadata, LLMAdapter, LLMResponse
from packages.core.adapters.deterministic import HeuristicNLIAdapter
from packages.core.adapters.lazy import LazySingleModelSlot, detect_onnx_support
from packages.core.db import dispose_engine, get_engine, get_session_factory, init_db
from packages.core.memory import get_process_memory_mb
from packages.retrieval.fts5 import (
    ensure_fts5_tables,
    index_chunk_fts,
    index_defeater_fts,
    search_chunks_fts,
    search_defeaters_fts,
)
from packages.verifier.engine import verify_evidence_against_claim
from research.datasets.challenge_v3 import generate_challenge_v3


def test_sqlite_fts5_chunk_and_defeater_search(tmp_path):
    url = f"sqlite:///{(tmp_path / 'fts5.db').as_posix()}"
    init_db(url)
    try:
        eng = get_engine(url)
        assert ensure_fts5_tables(eng) is True
        with get_session_factory(url)() as db:
            index_chunk_fts(db, "ch1", "ws1", "doc1", "Students must maintain 75% attendance to appear in examinations.")
            index_chunk_fts(db, "ch2", "ws1", "doc2", "Cafeteria serves roasted pumpkin soup every Wednesday.")
            index_defeater_fts(db, "def1", "ws1", "cl1", "EXCEPTION", "medical exemption waiver attendance examinations")
            db.commit()

            hits = search_chunks_fts(db, "ws1", "attendance examinations")
            assert len(hits) == 1
            assert hits[0]["chunk_id"] == "ch1"
            assert hits[0]["bm25_fts5_score"] > 0

            # Workspace isolation holds in FTS5!
            assert search_chunks_fts(db, "ws_other", "attendance examinations") == []

            dhits = search_defeaters_fts(db, "ws1", "medical exemption waiver")
            assert len(dhits) == 1
            assert dhits[0]["defeater_id"] == "def1"
    finally:
        dispose_engine(url)


def test_process_rss_measurement():
    mem = get_process_memory_mb()
    assert mem["rss_mb"] is not None and mem["rss_mb"] > 0
    assert mem["peak_working_set_mb"] is not None and mem["peak_working_set_mb"] >= mem["rss_mb"]


def test_lazy_single_model_slot_enforces_one_model_and_unload():
    slot = LazySingleModelSlot(idle_unload_seconds=0.0)
    m1 = slot.get_or_load("embed_small", lambda: {"name": "embed"})
    assert m1["name"] == "embed"
    m2 = slot.get_or_load("nli_small", lambda: {"name": "nli"})
    assert m2["name"] == "nli"
    stats = slot.stats()
    assert stats["loaded_model"] == "nli_small"
    assert stats["loads"] == 2
    assert stats["unloads"] == 1
    assert slot.unload_if_idle() is True
    assert slot.stats()["loaded_model"] is None
    assert "onnxruntime_installed" in detect_onnx_support()


class _CountingFakeAI(LLMAdapter):
    def __init__(self) -> None:
        self.calls = 0

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata("fake", "fake-ai", "real_ai", is_real_ai=True)

    def health_check(self):
        return {"status": "ok"}

    def generate(self, prompt: str, system_prompt: str = "", temperature: float = 0.0, json_mode: bool = False) -> LLMResponse:
        self.calls += 1
        return LLMResponse(
            text='{"verdict": "NARROWS", "confidence": 0.88, "defeater_type_matched": "EXCEPTION", "explanation": "Escalated"}',
            model_name="fake-ai",
            is_real_ai=True,
        )


def test_adaptive_verifier_skips_ai_for_confident_tier0_and_tier1_and_escalates_uncertain():
    nli = HeuristicNLIAdapter()
    fake_ai = _CountingFakeAI()

    # Tier-0 disjoint scope ID -> 0 AI calls!
    t0 = verify_evidence_against_claim(
        "Rule for cohort C0001 is 75%.",
        "Updated rule for cohort U9999 is 65%.",
        nli_adapter=nli,
        llm_adapter=fake_ai,
    )
    assert t0.verification_tier == "tier0_guardrail"
    assert t0.escalated_to_ai is False
    assert fake_ai.calls == 0

    # Confident Tier-1 exception -> 0 AI calls!
    t1 = verify_evidence_against_claim(
        "Students must maintain 75% attendance to appear in examinations.",
        "Students with approved medical exemptions may appear in examinations with 65% attendance.",
        nli_adapter=nli,
        llm_adapter=fake_ai,
    )
    assert t1.verdict == "NARROWS"
    assert t1.escalated_to_ai is False
    assert fake_ai.calls == 0

    # Jurisdiction mismatch -> Tier-1 UNCERTAIN -> escalates to Tier-2 AI!
    t2 = verify_evidence_against_claim(
        "Employees receive 12 weeks paid parental leave.",
        "Policy changed to 8 weeks paid parental leave.",
        nli_adapter=nli,
        llm_adapter=fake_ai,
        original_jurisdiction="EU",
        new_jurisdiction="US",
    )
    assert t2.verification_tier == "tier2_ai_escalated"
    assert t2.escalated_to_ai is True
    assert fake_ai.calls == 1


def test_challenge_v3_integrity():
    b = generate_challenge_v3()
    assert len(b.qa_items) == 30
    assert len(b.incoming_docs) == 360
    assert sum(1 for q in b.qa_items if q.is_indirect) >= 24
    assert b.source_type == "synthetic_challenge_v3"
    assert b.human_validated is False
