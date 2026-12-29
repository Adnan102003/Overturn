"""End-to-end incoming document monitoring pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.claims.graph import propagate_impact
from packages.core.adapters.factory import AdapterBundle
from packages.core.enums import Verdict
from packages.core.models import (
    Answer,
    Claim,
    ClaimEvidence,
    Defeater,
    Document,
    DocumentChunk,
    Question,
    VerificationResult,
)
from packages.defeaters.reverse_retrieval import reverse_retrieve_for_chunk
from packages.monitoring.alerts import create_alert_if_needed
from packages.security.audit import write_audit_log
from packages.verifier.engine import verify_evidence_against_claim
from packages.verifier.reviser import generate_revised_answer


@dataclass
class MonitoringSummary:
    document_id: str
    chunks_processed: int = 0
    candidates_retrieved: int = 0
    verifications_run: int = 0
    impacts_created: int = 0
    alerts_created: int = 0
    non_hit_audits: int = 0
    verdicts_breakdown: dict[str, int] = field(default_factory=dict)
    alert_ids: list[str] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)


def _best_original_source_meta(db: Session, claim_id: str) -> tuple[float, str | None, str | None]:
    ev = db.execute(
        select(ClaimEvidence).where(ClaimEvidence.claim_id == claim_id)
    ).scalars().first()
    if ev is None:
        return 0.7, None, None
    doc = db.get(Document, ev.document_id)
    if doc is None:
        return 0.7, None, None
    return (
        doc.source_authority,
        doc.effective_at.isoformat() if doc.effective_at else None,
        doc.jurisdiction,
    )


def monitor_incoming_document(
    db: Session,
    workspace_id: str,
    document: Document,
    chunks: list[DocumentChunk],
    adapters: AdapterBundle,
    budget_per_chunk: int = 15,
    non_hit_audit_rate: float = 0.05,
    max_propagation_depth: int = 5,
    max_alerts_per_doc: int = 50,
    actor_user_id: str | None = None,
) -> MonitoringSummary:
    summary = MonitoringSummary(document_id=document.id)

    for chunk in chunks:
        if chunk.is_duplicate:
            continue
        summary.chunks_processed += 1

        rev = reverse_retrieve_for_chunk(
            db=db,
            workspace_id=workspace_id,
            document=document,
            chunk=chunk,
            embedding_adapter=adapters.embedding,
            budget_per_chunk=budget_per_chunk,
            non_hit_audit_rate=non_hit_audit_rate,
        )
        summary.candidates_retrieved += len(rev.candidates)
        summary.non_hit_audits += len(rev.audited_non_hits)
        summary.diagnostics.append({"chunk_id": chunk.id, **rev.diagnostics})

        for cand in rev.candidates:
            claim = db.get(Claim, cand.claim_id)
            answer = db.get(Answer, cand.answer_id)
            if claim is None or answer is None:
                continue
            defeater = db.get(Defeater, cand.defeater_id) if cand.defeater_id else None
            orig_auth, orig_eff, orig_jur = _best_original_source_meta(db, claim.id)

            outcome = verify_evidence_against_claim(
                claim_text=claim.text,
                evidence_text=chunk.text,
                nli_adapter=adapters.nli,
                llm_adapter=adapters.llm,
                defeater_type_hint=defeater.defeater_type if defeater else None,
                original_authority=orig_auth,
                new_authority=document.source_authority,
                original_effective_iso=orig_eff,
                new_effective_iso=document.effective_at.isoformat() if document.effective_at else None,
                original_jurisdiction=orig_jur,
                new_jurisdiction=document.jurisdiction,
            )
            vr = VerificationResult(
                workspace_id=workspace_id,
                candidate_id=cand.id,
                document_id=document.id,
                chunk_id=chunk.id,
                claim_id=claim.id,
                answer_id=answer.id,
                verdict=outcome.verdict,
                confidence=outcome.confidence,
                defeater_type_matched=outcome.defeater_type_matched,
                nli_score=outcome.nli_score,
                authority_comparison_json=outcome.authority_comparison,
                temporal_comparison_json=outcome.temporal_comparison,
                scope_comparison_json=outcome.scope_comparison,
                explanation=outcome.explanation,
                verifier_model=outcome.verifier_model,
                latency_ms=outcome.latency_ms,
                trace_id=outcome.trace_id,
            )
            db.add(vr)
            cand.status = "verified"
            summary.verifications_run += 1
            summary.verdicts_breakdown[outcome.verdict] = summary.verdicts_breakdown.get(outcome.verdict, 0) + 1
            db.flush()

            if outcome.verdict == Verdict.UNRELATED.value:
                continue

            propagated = propagate_impact(
                db=db,
                workspace_id=workspace_id,
                root_claim=claim,
                trigger_document_id=document.id,
                verdict=outcome.verdict,
                verification_id=vr.id,
                reason=outcome.explanation,
                max_depth=max_propagation_depth,
            )
            summary.impacts_created += len(propagated)

            question = db.get(Question, answer.question_id)
            proposed_rev, _, _ = generate_revised_answer(
                question_text=question.text if question else "",
                original_answer_text=answer.text,
                original_citations=answer.citations_json or [],
                new_evidence_text=chunk.text,
                new_document_title=document.title,
                new_document_id=document.id,
                new_document_version=document.current_version,
                new_chunk_id=chunk.id,
                verdict=outcome.verdict,
                llm_adapter=adapters.llm,
            )

            for prop in propagated:
                if prop.answer is None:
                    continue
                trace = {
                    "trace_id": outcome.trace_id,
                    "defeater_id": defeater.id if defeater else None,
                    "defeater_type": defeater.defeater_type if defeater else outcome.defeater_type_matched,
                    "defeater_condition": defeater.condition_text if defeater else None,
                    "compiler_model": defeater.compiler_model if defeater else None,
                    "verifier_model": outcome.verifier_model,
                    "embedding_model": adapters.embedding.metadata.model_name,
                    "operating_mode": adapters.operating_mode,
                    "hybrid_score": cand.hybrid_score,
                    "semantic_score": cand.semantic_score,
                    "lexical_score": cand.lexical_score,
                    "entity_score": cand.entity_score,
                    "propagation_depth": prop.depth,
                    "authority_comparison": outcome.authority_comparison,
                    "scope_comparison": outcome.scope_comparison,
                }
                alert = create_alert_if_needed(
                    db=db,
                    workspace_id=workspace_id,
                    answer=prop.answer,
                    claim=prop.claim,
                    document=document,
                    chunk=chunk,
                    defeater_id=defeater.id if defeater else None,
                    verification_id=vr.id,
                    impact_event_id=prop.event.id,
                    verdict=outcome.verdict,
                    severity=prop.severity,
                    confidence=outcome.confidence,
                    explanation=outcome.explanation,
                    proposed_revision=proposed_rev if prop.depth == 0 else None,
                    trace=trace,
                    max_alerts_per_doc=max_alerts_per_doc,
                )
                if alert is not None:
                    summary.alerts_created += 1
                    summary.alert_ids.append(alert.id)

    write_audit_log(
        db=db,
        action="monitoring.document_evaluated",
        resource_type="document",
        resource_id=document.id,
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        actor_type="user" if actor_user_id else "worker",
        details={
            "chunks_processed": summary.chunks_processed,
            "candidates_retrieved": summary.candidates_retrieved,
            "verifications_run": summary.verifications_run,
            "alerts_created": summary.alerts_created,
            "verdicts": summary.verdicts_breakdown,
        },
    )
    db.flush()
    return summary
