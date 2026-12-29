"""Idempotent role seeding, system defaults, and synthetic demonstration loader."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.claims.extractor import persist_claims_for_answer
from packages.core.adapters.factory import AdapterBundle
from packages.core.enums import UserRole
from packages.core.models import (
    Answer,
    AnswerVersion,
    Collection,
    ModelConfiguration,
    Question,
    RoleRecord,
    SystemSetting,
    User,
    Workspace,
    WorkspaceMembership,
)
from packages.defeaters.index import index_defeaters_for_claim
from packages.ingestion.pipeline import ingest_document_content
from packages.monitoring.pipeline import monitor_incoming_document
from packages.retrieval.hybrid import hybrid_retrieve
from packages.security.audit import write_audit_log
from packages.security.permissions import ROLE_PERMISSIONS


def seed_roles_and_defaults(db: Session, operating_mode: str = "lightweight_demo") -> None:
    role_defs = [
        (UserRole.VIEWER.value, "Read-only access to permitted documents, answers, and alerts.", 1),
        (UserRole.ANALYST.value, "Upload documents, ask questions, inspect claims/defeaters, triage alerts, run benchmarks.", 2),
        (UserRole.WORKSPACE_MANAGER.value, "Manage workspace members, document permissions, approve revisions, manage API keys.", 3),
        (UserRole.ADMIN.value, "Full platform administration, user management, job queue, and system settings.", 4),
    ]
    for name, desc, level in role_defs:
        existing = db.get(RoleRecord, name)
        if existing is None:
            db.add(
                RoleRecord(
                    name=name,
                    description=desc,
                    level=level,
                    permissions_json=ROLE_PERMISSIONS.get(name, []),
                )
            )

    if db.execute(select(ModelConfiguration).where(ModelConfiguration.name == "default-local-cpu")).scalar_one_or_none() is None:
        db.add(
            ModelConfiguration(
                name="default-local-cpu",
                operating_mode=operating_mode,
                llm_provider="deterministic_local" if operating_mode != "real_ai" else "ollama",
                llm_model="extractive-grounded-v1" if operating_mode != "real_ai" else "llama3.2:3b",
                embedding_provider="local_hash_tfidf",
                embedding_model="hash-ngram-concept-384-v1",
                embedding_dim=384,
                parameters_json={"note": "CPU-friendly zero-download default configuration"},
                is_active=True,
            )
        )

    defaults = {
        "operating_mode": ({"mode": operating_mode}, "Active AI inference operating mode"),
        "retrieval": ({"top_k": 6, "chunk_size": 700, "chunk_overlap": 120}, "Hybrid RAG retrieval parameters"),
        "defeater_index": ({"reverse_budget_per_chunk": 15, "non_hit_audit_rate": 0.05}, "Reverse retrieval budget and audit rate"),
        "alerts": ({"max_alerts_per_doc": 50}, "Alert rate-limiting protection"),
    }
    for key, (val, desc) in defaults.items():
        if db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value_json=val, description=desc))

    db.flush()


def run_synthetic_demo_into_workspace(
    db: Session,
    workspace: Workspace,
    actor_user: User | None,
    adapters: AdapterBundle,
) -> dict[str, Any]:
    """Load the reproducible synthetic demonstration workflow (clearly labeled synthetic!).

    Demonstrates:
      1. Original policy docs (attendance 75%, contractor notice 30 days).
      2. Questions -> cited answers -> claim extraction -> typed Defeater Index compilation.
      3. Incoming exception circular (65% medical exemption) -> NARROWS alert + revision proposal!
      4. Incoming grant-funded circular (7 days' notice) -> NARROWS alert + revision proposal!
      5. Incoming unrelated bulletin (cafeteria menu) -> 0 false alarms!
    """
    col = db.execute(
        select(Collection).where(Collection.workspace_id == workspace.id, Collection.name == "Synthetic Demo Policies")
    ).scalar_one_or_none()
    if col is None:
        col = Collection(
            workspace_id=workspace.id,
            name="Synthetic Demo Policies",
            description="Illustrative synthetic documents demonstrating Overturn's Defeater Index. Not real institutional policies.",
            metadata_json={"synthetic": True},
        )
        db.add(col)
        db.flush()

    # Step 1: Original documents
    d1_text = (
        "Synthetic Academic Regulation Section 3.2 (ILLUSTRATIVE DEMO):\n"
        "Students must maintain 75% attendance in each enrolled course to appear in examinations. "
        "No student below this threshold may sit for final exams under standard policy."
    )
    d2_text = (
        "Synthetic Procurement Policy Section 4 (ILLUSTRATIVE DEMO):\n"
        "Standard contractor engagements require 30 days written notice prior to termination. "
        "All vendor terminations must be documented by the procurement office."
    )

    ing1 = ingest_document_content(
        db=db,
        workspace_id=workspace.id,
        title="[DEMO] Academic Attendance Policy",
        filename="demo_attendance_policy.txt",
        raw_bytes=d1_text.encode("utf-8"),
        embedding_adapter=adapters.embedding,
        collection_id=col.id,
        uploaded_by=actor_user.id if actor_user else None,
        source_authority=0.85,
        source_type="policy",
        jurisdiction="global",
        published_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        effective_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        is_synthetic=True,
    )
    ing2 = ingest_document_content(
        db=db,
        workspace_id=workspace.id,
        title="[DEMO] Contractor Notice Policy",
        filename="demo_contractor_policy.txt",
        raw_bytes=d2_text.encode("utf-8"),
        embedding_adapter=adapters.embedding,
        collection_id=col.id,
        uploaded_by=actor_user.id if actor_user else None,
        source_authority=0.85,
        source_type="policy",
        jurisdiction="global",
        published_at=datetime(2026, 3, 10, tzinfo=timezone.utc),
        effective_at=datetime(2026, 3, 10, tzinfo=timezone.utc),
        is_synthetic=True,
    )

    # Step 2: Historical questions & cited answers
    demo_qas = [
        (
            "What is the minimum attendance required to appear in examinations?",
            "Minimum attendance required is 75%. Students must maintain 75% attendance in each enrolled course to appear in examinations [1].",
        ),
        (
            "How much notice must a contractor receive before termination?",
            "Contractors must receive 30 days written notice prior to termination [1].",
        ),
    ]
    created_answers = []
    created_claims = 0
    created_defeaters = 0

    for q_text, a_text in demo_qas:
        retrieved, diag = hybrid_retrieve(
            db=db,
            workspace_id=workspace.id,
            query=q_text,
            embedding_adapter=adapters.embedding,
            user=actor_user,
            user_role="admin",
            top_k=3,
        )
        citations = [
            {
                "index": i + 1,
                "document_id": r.document_id,
                "document_title": r.document_title,
                "document_version": r.document_version,
                "chunk_id": r.chunk_id,
                "quote": r.text[:320],
                "char_start": r.char_start,
                "char_end": r.char_end,
                "score": r.hybrid_score,
            }
            for i, r in enumerate(retrieved[:2])
        ]
        q = Question(
            workspace_id=workspace.id,
            user_id=actor_user.id if actor_user else None,
            text=q_text,
            normalized_text=q_text.lower(),
            embedding_json=adapters.embedding.embed_one(q_text),
            metadata_json={"synthetic_demo": True},
        )
        db.add(q)
        db.flush()

        ans = Answer(
            workspace_id=workspace.id,
            question_id=q.id,
            text=a_text,
            original_text=a_text,
            citations_json=citations,
            retrieval_diagnostics_json=diag,
            lifecycle_state="ACTIVE",
            is_watched=True,
            operating_mode=adapters.operating_mode,
            model_name=adapters.llm.metadata.model_name,
            source_system="overturn_demo",
            created_by=actor_user.id if actor_user else None,
        )
        db.add(ans)
        db.flush()

        db.add(
            AnswerVersion(
                answer_id=ans.id,
                workspace_id=workspace.id,
                version_number=1,
                text=a_text,
                citations_json=citations,
                change_reason="Initial synthetic demo answer",
                status="approved",
                created_by=actor_user.id if actor_user else None,
            )
        )
        claims = persist_claims_for_answer(db, workspace.id, ans, adapters.embedding, adapters.llm)
        created_claims += len(claims)
        for cl in claims:
            defs = index_defeaters_for_claim(db, workspace.id, cl, adapters.embedding, adapters.llm)
            created_defeaters += len(defs)
        created_answers.append(ans.id)

    # Step 3: Incoming documents (2 exceptions + 1 unrelated noise document)
    incoming_specs = [
        (
            "[DEMO] Medical Exemption Circular",
            "demo_medical_exemption.txt",
            "Synthetic Registrar Circular (ILLUSTRATIVE DEMO): Students with approved medical exemptions may appear in examinations with 65% attendance, notwithstanding the standard attendance requirement.",
            0.90,
            "circular",
            datetime(2026, 6, 1, tzinfo=timezone.utc),
        ),
        (
            "[DEMO] Grant-Funded Contractor Circular",
            "demo_grant_contractor_circular.txt",
            "Synthetic Finance Circular (ILLUSTRATIVE DEMO): Grant-funded contractor engagements may be ended on 7 days' notice when sponsor funding concludes, providing an exception to the standard notice period.",
            0.88,
            "circular",
            datetime(2026, 6, 15, tzinfo=timezone.utc),
        ),
        (
            "[DEMO] Cafeteria Menu Update (Unrelated)",
            "demo_cafeteria_menu.txt",
            "Synthetic Facilities Note: The campus cafeteria will serve roasted pumpkin soup and seasonal salads every Wednesday during autumn. Bicycle parking racks remain open.",
            0.40,
            "bulletin",
            datetime(2026, 6, 20, tzinfo=timezone.utc),
        ),
    ]

    monitoring_results = []
    for title, fname, body, auth, stype, eff in incoming_specs:
        ing = ingest_document_content(
            db=db,
            workspace_id=workspace.id,
            title=title,
            filename=fname,
            raw_bytes=body.encode("utf-8"),
            embedding_adapter=adapters.embedding,
            collection_id=col.id,
            uploaded_by=actor_user.id if actor_user else None,
            source_authority=auth,
            source_type=stype,
            jurisdiction="global",
            published_at=eff,
            effective_at=eff,
            is_synthetic=True,
        )
        mon = monitor_incoming_document(
            db=db,
            workspace_id=workspace.id,
            document=ing.document,
            chunks=ing.chunks,
            adapters=adapters,
            actor_user_id=actor_user.id if actor_user else None,
        )
        monitoring_results.append(
            {
                "document_title": title,
                "document_id": ing.document.id,
                "candidates_retrieved": mon.candidates_retrieved,
                "verifications_run": mon.verifications_run,
                "alerts_created": mon.alerts_created,
                "verdicts": mon.verdicts_breakdown,
            }
        )

    write_audit_log(
        db=db,
        action="demo.seeded",
        resource_type="workspace",
        resource_id=workspace.id,
        workspace_id=workspace.id,
        actor_user_id=actor_user.id if actor_user else None,
        details={
            "answers": len(created_answers),
            "claims": created_claims,
            "defeaters": created_defeaters,
            "operating_mode": adapters.operating_mode,
        },
    )
    db.flush()

    return {
        "synthetic": True,
        "operating_mode": adapters.operating_mode,
        "workspace_id": workspace.id,
        "documents_ingested": 5,
        "initial_policy_ids": [ing1.document.id, ing2.document.id],
        "answers_created": len(created_answers),
        "claims_extracted": created_claims,
        "defeaters_compiled": created_defeaters,
        "monitoring_results": monitoring_results,
    }


def ensure_default_workspace_for_user(db: Session, user: User) -> Workspace:
    existing_mem = db.execute(
        select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)
    ).scalars().first()
    if existing_mem:
        ws = db.get(Workspace, existing_mem.workspace_id)
        if ws:
            return ws

    slug = f"ws-{user.id[:8]}"
    ws = Workspace(
        name=f"{user.full_name}'s Workspace",
        slug=slug,
        description="Default workspace created automatically.",
        created_by=user.id,
    )
    db.add(ws)
    db.flush()
    db.add(
        WorkspaceMembership(
            workspace_id=ws.id,
            user_id=user.id,
            role=UserRole.ADMIN.value if user.global_role == UserRole.ADMIN.value else UserRole.WORKSPACE_MANAGER.value,
        )
    )
    db.flush()
    return ws
