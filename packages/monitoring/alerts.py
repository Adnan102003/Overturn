"""Alert creation, deduplication, rate limiting, and permission-safe visibility."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from packages.core.enums import AlertSeverity, AlertStatus, Verdict
from packages.core.models import (
    Alert,
    Answer,
    Claim,
    Document,
    DocumentChunk,
    Notification,
    User,
    WorkspaceMembership,
)
from packages.security.permissions import can_user_read_document
from packages.security.sanitize import sha256_text


def create_alert_if_needed(
    db: Session,
    workspace_id: str,
    answer: Answer,
    claim: Claim,
    document: Document,
    chunk: DocumentChunk | None,
    defeater_id: str | None,
    verification_id: str | None,
    impact_event_id: str | None,
    verdict: str,
    severity: str,
    confidence: float,
    explanation: str,
    proposed_revision: str | None = None,
    trace: dict | None = None,
    max_alerts_per_doc: int = 50,
) -> Alert | None:
    if verdict == Verdict.UNRELATED.value:
        return None

    # Rate-limit alerts per incoming document so a poisoned file cannot flood users
    existing_for_doc = db.execute(
        select(func.count(Alert.id)).where(
            Alert.workspace_id == workspace_id,
            Alert.document_id == document.id,
        )
    ).scalar_one()
    if existing_for_doc >= max_alerts_per_doc:
        return None

    dedup_key = sha256_text(f"{workspace_id}|{answer.id}|{claim.id}|{document.id}|{document.current_version}|{verdict}")
    exists = db.execute(
        select(Alert).where(
            Alert.workspace_id == workspace_id,
            Alert.dedup_key == dedup_key,
        )
    ).scalar_one_or_none()
    if exists is not None:
        return None

    title_map = {
        Verdict.OVERTURNS.value: f"Answer invalidated by {document.title}",
        Verdict.NARROWS.value: f"New exception/scope change affects answer ({document.title})",
        Verdict.EXTENDS.value: f"New addition extends answer ({document.title})",
        Verdict.UNCERTAIN.value: f"Potential conflict needs review ({document.title})",
    }
    alert = Alert(
        workspace_id=workspace_id,
        answer_id=answer.id,
        claim_id=claim.id,
        defeater_id=defeater_id,
        document_id=document.id,
        chunk_id=chunk.id if chunk else None,
        verification_id=verification_id,
        impact_event_id=impact_event_id,
        dedup_key=dedup_key,
        title=title_map.get(verdict, f"Impact detected ({document.title})")[:290],
        verdict=verdict,
        severity=severity or AlertSeverity.MEDIUM.value,
        status=AlertStatus.UNREAD.value,
        confidence=confidence,
        explanation=explanation,
        old_claim_text=claim.text,
        new_evidence_text=chunk.text if chunk else "",
        original_answer_text=answer.original_text,
        proposed_revision_text=proposed_revision,
        trace_json=trace or {},
    )
    db.add(alert)
    db.flush()

    # Permission-safe in-app notification creation: NEVER reveal restricted documents!
    memberships = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id)
    ).scalars().all()
    for mem in memberships:
        user = db.get(User, mem.user_id)
        if user and can_user_read_document(db, user, mem.role, document):
            db.add(
                Notification(
                    workspace_id=workspace_id,
                    user_id=user.id,
                    alert_id=alert.id,
                    channel="in_app",
                    title=alert.title[:235],
                    message=f"Verdict: {verdict} ({int(confidence * 100)}% confidence). {explanation[:220]}",
                    is_read=False,
                )
            )
    db.flush()
    return alert
