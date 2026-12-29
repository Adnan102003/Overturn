"""Persistent DB-backed background job queue with retries, backoff, and idempotency."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.adapters.factory import AdapterBundle
from packages.core.enums import JobStatus
from packages.core.ids import utc_now
from packages.core.models import BackgroundJob, Claim, Document, DocumentChunk
from packages.defeaters.index import index_defeaters_for_claim
from packages.monitoring.pipeline import monitor_incoming_document
from packages.security.audit import write_audit_log


def enqueue_job(
    db: Session,
    job_type: str,
    payload: dict[str, Any],
    workspace_id: str | None = None,
    idempotency_key: str | None = None,
    max_attempts: int = 3,
) -> BackgroundJob:
    if idempotency_key:
        existing = db.execute(
            select(BackgroundJob).where(BackgroundJob.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    job = BackgroundJob(
        workspace_id=workspace_id,
        job_type=job_type,
        payload_json=payload,
        idempotency_key=idempotency_key,
        status=JobStatus.QUEUED.value,
        attempts=0,
        max_attempts=max(1, max_attempts),
        run_at=utc_now(),
    )
    db.add(job)
    db.flush()
    return job


def execute_job(db: Session, job: BackgroundJob, adapters: AdapterBundle) -> BackgroundJob:
    job.status = JobStatus.RUNNING.value
    job.started_at = utc_now()
    job.attempts += 1
    db.flush()

    try:
        payload = job.payload_json or {}
        if job.job_type == "monitor_document":
            doc_id = payload["document_id"]
            doc = db.get(Document, doc_id)
            if doc is None:
                raise ValueError(f"Document {doc_id} not found.")
            chunks = db.execute(
                select(DocumentChunk).where(
                    DocumentChunk.document_id == doc.id,
                    DocumentChunk.version_number == doc.current_version,
                    DocumentChunk.is_active.is_(True),
                )
            ).scalars().all()
            summary = monitor_incoming_document(
                db=db,
                workspace_id=doc.workspace_id,
                document=doc,
                chunks=chunks,
                adapters=adapters,
                budget_per_chunk=int(payload.get("budget_per_chunk", 15)),
                non_hit_audit_rate=float(payload.get("non_hit_audit_rate", 0.05)),
                max_propagation_depth=int(payload.get("max_propagation_depth", 5)),
                max_alerts_per_doc=int(payload.get("max_alerts_per_doc", 50)),
            )
            job.result_json = {
                "chunks_processed": summary.chunks_processed,
                "candidates_retrieved": summary.candidates_retrieved,
                "verifications_run": summary.verifications_run,
                "impacts_created": summary.impacts_created,
                "alerts_created": summary.alerts_created,
                "verdicts": summary.verdicts_breakdown,
            }
        elif job.job_type == "compile_defeaters":
            claim_id = payload["claim_id"]
            claim = db.get(Claim, claim_id)
            if claim is None:
                raise ValueError(f"Claim {claim_id} not found.")
            defs = index_defeaters_for_claim(
                db=db,
                workspace_id=claim.workspace_id,
                claim=claim,
                embedding_adapter=adapters.embedding,
                llm_adapter=adapters.llm,
                force_recompile=bool(payload.get("force_recompile", False)),
            )
            job.result_json = {"defeaters_compiled": len(defs)}
        else:
            raise ValueError(f"Unknown job type: {job.job_type}")

        job.status = JobStatus.COMPLETED.value
        job.completed_at = utc_now()
        job.error_message = None
    except Exception as exc:
        job.error_message = str(exc)
        if job.attempts >= job.max_attempts:
            job.status = JobStatus.DEAD_LETTER.value
        else:
            job.status = JobStatus.FAILED.value
            backoff_seconds = min(300, 2 ** job.attempts * 5)
            job.run_at = utc_now() + timedelta(seconds=backoff_seconds)
        write_audit_log(
            db=db,
            action="job.failed",
            resource_type="background_job",
            resource_id=job.id,
            workspace_id=job.workspace_id,
            actor_type="worker",
            details={"job_type": job.job_type, "attempts": job.attempts, "error": str(exc)},
        )

    db.flush()
    return job


def process_pending_jobs(db: Session, adapters: AdapterBundle, limit: int = 20) -> dict[str, int]:
    now = utc_now()
    jobs = db.execute(
        select(BackgroundJob)
        .where(
            BackgroundJob.status.in_([JobStatus.QUEUED.value, JobStatus.FAILED.value]),
            BackgroundJob.run_at <= now,
        )
        .order_by(BackgroundJob.created_at.asc())
        .limit(limit)
    ).scalars().all()

    completed = 0
    failed = 0
    for job in jobs:
        execute_job(db, job, adapters)
        if job.status == JobStatus.COMPLETED.value:
            completed += 1
        else:
            failed += 1
    return {"processed": len(jobs), "completed": completed, "failed": failed}
