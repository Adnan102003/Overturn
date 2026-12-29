"""Claim & answer dependency graph traversal with cycle protection and cascading propagation."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.enums import AlertSeverity, ClaimState, Verdict
from packages.core.models import Answer, Claim, ClaimDependency, ImpactEvent


@dataclass
class PropagatedImpact:
    event: ImpactEvent
    claim: Claim
    answer: Answer | None
    depth: int
    severity: str


def _verdict_to_claim_state(verdict: str, depth: int) -> str:
    if depth == 0:
        if verdict == Verdict.OVERTURNS.value:
            return ClaimState.INVALIDATED.value
        if verdict == Verdict.NARROWS.value:
            return ClaimState.POTENTIALLY_STALE.value
        if verdict == Verdict.EXTENDS.value:
            return ClaimState.UNDER_REVIEW.value
        if verdict == Verdict.UNCERTAIN.value:
            return ClaimState.UNDER_REVIEW.value
        return ClaimState.ACTIVE.value
    # Downstream dependent claims become UNDER_REVIEW / POTENTIALLY_STALE
    if verdict == Verdict.OVERTURNS.value:
        return ClaimState.POTENTIALLY_STALE.value
    return ClaimState.UNDER_REVIEW.value


def _verdict_to_severity(verdict: str, depth: int) -> str:
    if verdict == Verdict.OVERTURNS.value:
        return AlertSeverity.CRITICAL.value if depth == 0 else AlertSeverity.HIGH.value
    if verdict == Verdict.NARROWS.value:
        return AlertSeverity.HIGH.value if depth == 0 else AlertSeverity.MEDIUM.value
    if verdict == Verdict.EXTENDS.value:
        return AlertSeverity.MEDIUM.value if depth == 0 else AlertSeverity.LOW.value
    if verdict == Verdict.UNCERTAIN.value:
        return AlertSeverity.LOW.value
    return AlertSeverity.INFO.value


def propagate_impact(
    db: Session,
    workspace_id: str,
    root_claim: Claim,
    trigger_document_id: str,
    verdict: str,
    verification_id: str | None,
    reason: str,
    max_depth: int = 5,
) -> list[PropagatedImpact]:
    """BFS traversal through ClaimDependency edges with strict cycle protection."""
    if verdict == Verdict.UNRELATED.value:
        return []

    visited: set[str] = set()
    queue: deque[tuple[Claim, int, list[str]]] = deque([(root_claim, 0, [root_claim.id])])
    impacts: list[PropagatedImpact] = []

    while queue:
        current, depth, path = queue.popleft()
        if current.id in visited:
            continue
        visited.add(current.id)

        prev_state = current.state
        new_state = _verdict_to_claim_state(verdict, depth)
        severity = _verdict_to_severity(verdict, depth)

        # Never downgrade INVALIDATED back to UNDER_REVIEW automatically
        rank = {
            ClaimState.ACTIVE.value: 0,
            ClaimState.UNDER_REVIEW.value: 1,
            ClaimState.POTENTIALLY_STALE.value: 2,
            ClaimState.INVALIDATED.value: 3,
            ClaimState.SUPERSEDED.value: 4,
            ClaimState.ARCHIVED.value: 5,
        }
        if rank.get(new_state, 0) >= rank.get(prev_state, 0):
            current.state = new_state

        answer = db.get(Answer, current.answer_id)
        if answer and rank.get(new_state, 0) >= rank.get(answer.lifecycle_state, 0):
            answer.lifecycle_state = new_state

        event = ImpactEvent(
            workspace_id=workspace_id,
            verification_id=verification_id,
            trigger_document_id=trigger_document_id,
            root_claim_id=root_claim.id,
            affected_claim_id=current.id,
            affected_answer_id=current.answer_id,
            propagation_depth=depth,
            severity=severity,
            previous_state=prev_state,
            new_state=current.state,
            reason=reason if depth == 0 else f"Propagated from claim {root_claim.id[:8]} (depth {depth}): {reason}",
            path_json=path,
        )
        db.add(event)
        db.flush()

        impacts.append(
            PropagatedImpact(event=event, claim=current, answer=answer, depth=depth, severity=severity)
        )

        if depth < max_depth:
            edges = db.execute(
                select(ClaimDependency).where(
                    ClaimDependency.workspace_id == workspace_id,
                    ClaimDependency.source_claim_id == current.id,
                )
            ).scalars().all()
            for edge in edges:
                if edge.dependent_claim_id not in visited:
                    dep_claim = db.get(Claim, edge.dependent_claim_id)
                    if dep_claim is not None:
                        queue.append((dep_claim, depth + 1, path + [dep_claim.id]))

    return impacts


def build_dependency_graph_payload(db: Session, workspace_id: str) -> dict:
    """Return nodes & edges for frontend dependency graph visualization."""
    claims = db.execute(select(Claim).where(Claim.workspace_id == workspace_id)).scalars().all()
    edges = db.execute(select(ClaimDependency).where(ClaimDependency.workspace_id == workspace_id)).scalars().all()
    answers = {
        a.id: a
        for a in db.execute(select(Answer).where(Answer.workspace_id == workspace_id)).scalars().all()
    }
    nodes = [
        {
            "id": c.id,
            "type": "claim",
            "label": c.text[:80] + ("..." if len(c.text) > 80 else ""),
            "full_text": c.text,
            "state": c.state,
            "entity": c.entity,
            "attribute": c.attribute,
            "value": c.value,
            "answer_id": c.answer_id,
            "answer_state": answers[c.answer_id].lifecycle_state if c.answer_id in answers else "ACTIVE",
        }
        for c in claims
    ]
    links = [
        {
            "id": e.id,
            "source": e.source_claim_id,
            "target": e.dependent_claim_id,
            "relation_type": e.relation_type,
            "weight": e.weight,
        }
        for e in edges
    ]
    return {"nodes": nodes, "edges": links, "node_count": len(nodes), "edge_count": len(links)}
