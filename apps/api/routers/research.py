"""Research datasets, benchmark runner, ablations, and experiment comparison API with RBAC & isolation."""

from __future__ import annotations

import re
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api.dependencies import get_current_user, get_db
from packages.core.enums import UserRole
from packages.core.models import (
    BenchmarkCase,
    BenchmarkDataset,
    BenchmarkResult,
    Experiment,
    User,
    WorkspaceMembership,
)
from packages.security.audit import write_audit_log
from packages.security.permissions import get_effective_workspace_role, has_permission, has_role_at_least
from packages.security.rate_limit import SlidingWindowRateLimiter
from research.benchmarks.runner import execute_ablation_suite, execute_benchmark_suite
from research.datasets.generator import generate_benchmark

router = APIRouter(prefix="/api/v1/research", tags=["Research & Benchmarks"])

_DATASET_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{3,80}$")
_VALID_SPLITS = frozenset({"dev", "test", "smoke"})
_VALID_VISIBILITY = frozenset({"public", "workspace", "private"})
_research_rate_limiter = SlidingWindowRateLimiter()
_benchmark_exec_lock = threading.Lock()


class RunExperimentRequest(BaseModel):
    dataset_name: str = Field(default="overturn_smoke_v1", min_length=3, max_length=80)
    split: str = "test"
    candidate_budget: int = Field(default=10, ge=1, le=50)
    seed: int = Field(default=42, ge=0, le=999999)
    smoke: bool = True
    workspace_id: str | None = None
    visibility: str = "workspace"


class DatasetUpdateRequest(BaseModel):
    visibility: str | None = None
    description: str | None = None


def _user_workspace_ids(db: Session, user: User) -> set[str]:
    mems = db.execute(select(WorkspaceMembership.workspace_id).where(WorkspaceMembership.user_id == user.id)).scalars().all()
    return set(mems)


def _is_admin(user: User) -> bool:
    return has_role_at_least(user.global_role, UserRole.ADMIN.value)


def _can_read_resource(db: Session, user: User, workspace_id: str | None, created_by: str | None, visibility: str) -> bool:
    if _is_admin(user):
        return True
    if visibility == "public":
        return True
    if created_by and created_by == user.id:
        return True
    if visibility == "workspace" and workspace_id:
        return get_effective_workspace_role(db, user, workspace_id) is not None
    return False


def _resolve_research_role(db: Session, user: User, workspace_id: str | None) -> str:
    if _is_admin(user):
        return UserRole.ADMIN.value
    if workspace_id:
        ws_role = get_effective_workspace_role(db, user, workspace_id)
        if ws_role is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you are not a member of the specified workspace.",
            )
        return ws_role
    return user.global_role


def _enforce_research_run_limits(user: User, request: Request, db: Session, workspace_id: str | None, limit_per_min: int = 5) -> None:
    allowed, _ = _research_rate_limiter.allow(f"research_run:{user.id}", limit=limit_per_min, window_seconds=60.0)
    if not allowed:
        write_audit_log(
            db=db,
            action="research.rate_limited",
            resource_type="experiment",
            workspace_id=workspace_id,
            actor_user_id=user.id,
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Research benchmark rate limit exceeded. Please wait before launching another run.",
        )


@router.get("/datasets")
def list_datasets(
    workspace_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if workspace_id:
        _resolve_research_role(db, user, workspace_id)
    rows = db.execute(select(BenchmarkDataset).order_by(BenchmarkDataset.created_at.desc())).scalars().all()
    ws_ids = _user_workspace_ids(db, user) if not _is_admin(user) else set()
    visible = []
    for d in rows:
        if workspace_id and d.workspace_id and d.workspace_id != workspace_id and d.visibility != "public":
            continue
        if _is_admin(user) or d.visibility == "public" or d.created_by == user.id or (d.visibility == "workspace" and d.workspace_id in ws_ids):
            visible.append(d)
    return {
        "items": [
            {
                "id": d.id,
                "name": d.name,
                "version": d.version,
                "description": d.description,
                "source_type": d.source_type,
                "license_info": d.license_info,
                "is_frozen": d.is_frozen,
                "workspace_id": d.workspace_id,
                "created_by": d.created_by,
                "visibility": d.visibility,
                "split_counts": d.split_counts_json or {},
                "metadata": d.metadata_json or {},
                "created_at": d.created_at.isoformat(),
            }
            for d in visible
        ]
    }


@router.get("/datasets/{dataset_id}")
def get_dataset(
    dataset_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    d = db.get(BenchmarkDataset, dataset_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if not _can_read_resource(db, user, d.workspace_id, d.created_by, d.visibility):
        raise HTTPException(status_code=403, detail="Access denied for this dataset.")
    return {
        "id": d.id,
        "name": d.name,
        "version": d.version,
        "description": d.description,
        "source_type": d.source_type,
        "license_info": d.license_info,
        "is_frozen": d.is_frozen,
        "workspace_id": d.workspace_id,
        "created_by": d.created_by,
        "visibility": d.visibility,
        "split_counts": d.split_counts_json or {},
        "metadata": d.metadata_json or {},
        "created_at": d.created_at.isoformat(),
    }


@router.patch("/datasets/{dataset_id}")
def update_dataset(
    dataset_id: str,
    payload: DatasetUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    d = db.get(BenchmarkDataset, dataset_id)
    if d is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if not (_is_admin(user) or (d.created_by and d.created_by == user.id and d.visibility != "public")):
        raise HTTPException(status_code=403, detail="Only the dataset owner or an administrator may modify dataset permissions.")
    if payload.visibility is not None:
        vis = payload.visibility.lower().strip()
        if vis not in _VALID_VISIBILITY:
            raise HTTPException(status_code=400, detail="Invalid visibility. Choose public, workspace, or private.")
        if vis == "public" and not _is_admin(user):
            raise HTTPException(status_code=403, detail="Only administrators may publish datasets globally.")
        d.visibility = vis
    if payload.description is not None:
        d.description = payload.description.strip()[:1000]
    write_audit_log(
        db=db,
        action="research.dataset_updated",
        resource_type="benchmark_dataset",
        resource_id=d.id,
        workspace_id=d.workspace_id,
        actor_user_id=user.id,
        details={"visibility": d.visibility},
        ip_address=request.client.host if request.client else None,
    )
    return {"id": d.id, "visibility": d.visibility, "description": d.description}


@router.post("/experiments/run")
def run_experiment(
    payload: RunExperimentRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _DATASET_NAME_RE.match(payload.dataset_name):
        raise HTTPException(status_code=400, detail="Invalid dataset_name. Use 3-80 alphanumeric, underscore, or hyphen characters.")
    split = payload.split.lower().strip()
    if split not in _VALID_SPLITS:
        raise HTTPException(status_code=400, detail=f"Invalid split. Allowed: {sorted(_VALID_SPLITS)}")
    vis = payload.visibility.lower().strip()
    if vis not in _VALID_VISIBILITY:
        raise HTTPException(status_code=400, detail=f"Invalid visibility. Allowed: {sorted(_VALID_VISIBILITY)}")
    if vis == "public" and not _is_admin(user):
        raise HTTPException(status_code=403, detail="Only administrators may create public benchmark runs.")

    effective_role = _resolve_research_role(db, user, payload.workspace_id)
    if not has_permission(effective_role, "research:run"):
        write_audit_log(
            db=db,
            action="research.access_denied",
            resource_type="experiment",
            workspace_id=payload.workspace_id,
            actor_user_id=user.id,
            details={"reason": "missing research:run permission", "role": effective_role},
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(status_code=403, detail="Permission denied: requires 'research:run' (analyst or higher).")

    # Resource exhaustion guard: full 2,000-doc benchmark requires workspace_manager or admin
    if not payload.smoke and not has_role_at_least(effective_role, UserRole.WORKSPACE_MANAGER.value):
        raise HTTPException(
            status_code=403,
            detail="Full 2,000-document benchmark requires workspace_manager or admin role.",
        )

    _enforce_research_run_limits(user, request, db, payload.workspace_id, limit_per_min=5)

    if not _benchmark_exec_lock.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Another benchmark execution is already running. Please retry shortly.",
        )

    try:
        if payload.smoke:
            bundle = generate_benchmark(
                name=payload.dataset_name,
                num_affected=40,
                num_unaffected=40,
                num_incoming_docs=240,
                seed=payload.seed,
                is_frozen=True,
            )
        else:
            bundle = generate_benchmark(
                name=payload.dataset_name,
                num_affected=200,
                num_unaffected=200,
                num_incoming_docs=2000,
                seed=payload.seed,
                is_frozen=True,
            )

        ds = db.execute(select(BenchmarkDataset).where(BenchmarkDataset.name == bundle.name)).scalar_one_or_none()
        if ds is not None and not _can_read_resource(db, user, ds.workspace_id, ds.created_by, ds.visibility):
            raise HTTPException(status_code=403, detail="Dataset name conflicts with a restricted dataset.")
        if ds is None:
            ds = BenchmarkDataset(
                name=bundle.name,
                version=bundle.version,
                description="Synthetic indirect-defeat benchmark (NOT human-validated). Includes exceptions, scope changes, new list members, counterexamples, value changes, and hard negatives.",
                source_type=bundle.source_type,
                license_info="MIT",
                is_frozen=bundle.is_frozen,
                workspace_id=payload.workspace_id,
                created_by=user.id,
                visibility=vis if payload.workspace_id or _is_admin(user) else "private",
                split_counts_json={
                    "qa_total": len(bundle.qa_items),
                    "incoming_docs": len(bundle.incoming_docs),
                    "indirect_cases": sum(1 for q in bundle.qa_items if q.is_indirect and q.is_affected),
                },
                metadata_json={"checksum": bundle.checksum, "human_validated": False},
            )
            db.add(ds)
            db.flush()
            for q in bundle.qa_items[:120]:
                db.add(
                    BenchmarkCase(
                        dataset_id=ds.id,
                        external_case_id=q.id,
                        split=q.split,
                        category=q.category,
                        is_indirect=q.is_indirect,
                        question=q.question,
                        original_doc=q.original_doc,
                        original_answer=q.original_answer,
                        incoming_doc="",
                        expected_affected=q.is_affected,
                        expected_verdict=q.expected_verdict,
                        human_validated=False,
                    )
                )
            db.flush()

        results_dir = Path("research/results")
        out = execute_benchmark_suite(
            bundle=bundle,
            split=split,
            candidate_budget=payload.candidate_budget,
            seed=payload.seed,
            save_dir=results_dir,
        )

        exp_vis = vis if (payload.workspace_id or _is_admin(user)) else "private"
        exp = Experiment(
            dataset_id=ds.id,
            workspace_id=payload.workspace_id,
            created_by=user.id,
            visibility=exp_vis,
            name=f"{bundle.name} ({split}, k={payload.candidate_budget})",
            split=split,
            random_seed=payload.seed,
            operating_mode=out["operating_mode"],
            model_version=out["model_version"],
            config_json={"candidate_budget": payload.candidate_budget, "smoke": payload.smoke},
            summary_json=out["hypothesis_assessment"],
            hypothesis_status=out["hypothesis_assessment"]["status"],
            status="completed",
            raw_output_path=out.get("raw_output_path"),
        )
        db.add(exp)
        db.flush()

        for r in out["results"]:
            db.add(
                BenchmarkResult(
                    experiment_id=exp.id,
                    method_name=r["method_name"],
                    candidate_budget=r["candidate_budget"],
                    precision=r["precision"],
                    recall=r["recall"],
                    f1=r["f1"],
                    indirect_recall=r["indirect_recall"],
                    false_positive_rate=r["false_positive_rate"],
                    false_negative_rate=r["false_negative_rate"],
                    candidate_recall=r["candidate_recall"],
                    verifier_calls=r["verifier_calls"],
                    verifier_call_ratio=r["verifier_call_ratio"],
                    compilation_calls=r["compilation_calls"],
                    total_model_calls=r["total_model_calls"],
                    retrieval_latency_ms=r["retrieval_latency_ms"],
                    end_to_end_latency_ms=r["end_to_end_latency_ms"],
                    metrics_json=r,
                )
            )
        write_audit_log(
            db=db,
            action="research.experiment_completed",
            resource_type="experiment",
            resource_id=exp.id,
            workspace_id=payload.workspace_id,
            actor_user_id=user.id,
            details={"dataset": bundle.name, "smoke": payload.smoke, "budget": payload.candidate_budget, "visibility": exp_vis},
            ip_address=request.client.host if request.client else None,
        )
        db.flush()
        return {"experiment_id": exp.id, "workspace_id": exp.workspace_id, "visibility": exp.visibility, "created_by": exp.created_by, **out}
    finally:
        _benchmark_exec_lock.release()


def _serialize_experiment(db: Session, e: Experiment) -> dict:
    res = db.execute(select(BenchmarkResult).where(BenchmarkResult.experiment_id == e.id)).scalars().all()
    return {
        "id": e.id,
        "dataset_id": e.dataset_id,
        "workspace_id": e.workspace_id,
        "created_by": e.created_by,
        "visibility": e.visibility,
        "name": e.name,
        "split": e.split,
        "random_seed": e.random_seed,
        "operating_mode": e.operating_mode,
        "model_version": e.model_version,
        "hypothesis_status": e.hypothesis_status,
        "summary": e.summary_json or {},
        "raw_output_path": e.raw_output_path,
        "created_at": e.created_at.isoformat(),
        "results": [
            {
                "method_name": r.method_name,
                "precision": r.precision,
                "recall": r.recall,
                "f1": r.f1,
                "indirect_recall": r.indirect_recall,
                "false_positive_rate": r.false_positive_rate,
                "candidate_recall": r.candidate_recall,
                "verifier_calls": r.verifier_calls,
                "verifier_call_ratio": r.verifier_call_ratio,
                "compilation_calls": r.compilation_calls,
                "retrieval_latency_ms": r.retrieval_latency_ms,
                "end_to_end_latency_ms": r.end_to_end_latency_ms,
            }
            for r in res
        ],
    }


@router.get("/experiments")
def list_experiments(
    workspace_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if workspace_id:
        _resolve_research_role(db, user, workspace_id)
    exps = db.execute(select(Experiment).order_by(Experiment.created_at.desc())).scalars().all()
    ws_ids = _user_workspace_ids(db, user) if not _is_admin(user) else set()
    visible = []
    for e in exps:
        if workspace_id and e.workspace_id != workspace_id and e.visibility != "public":
            continue
        if _is_admin(user) or e.visibility == "public" or e.created_by == user.id or (e.visibility == "workspace" and e.workspace_id in ws_ids):
            visible.append(e)
    return {"items": [_serialize_experiment(db, e) for e in visible]}


@router.get("/experiments/{experiment_id}")
def get_experiment(
    experiment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    e = db.get(Experiment, experiment_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    if not _can_read_resource(db, user, e.workspace_id, e.created_by, e.visibility):
        raise HTTPException(status_code=403, detail="Access denied for this experiment.")
    return _serialize_experiment(db, e)


@router.delete("/experiments/{experiment_id}")
def delete_experiment(
    experiment_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    e = db.get(Experiment, experiment_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    if not (_is_admin(user) or (e.created_by and e.created_by == user.id)):
        raise HTTPException(status_code=403, detail="Only the experiment owner or an administrator may delete this experiment.")
    ws_id = e.workspace_id
    db.delete(e)
    write_audit_log(
        db=db,
        action="research.experiment_deleted",
        resource_type="experiment",
        resource_id=experiment_id,
        workspace_id=ws_id,
        actor_user_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    return {"status": "deleted", "id": experiment_id}


@router.post("/ablations/run")
def run_ablations(
    request: Request,
    budget: int = Query(default=10, ge=1, le=50),
    seed: int = Query(default=42, ge=0, le=999999),
    workspace_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    effective_role = _resolve_research_role(db, user, workspace_id)
    if not has_permission(effective_role, "research:run"):
        raise HTTPException(status_code=403, detail="Permission denied: requires 'research:run' (analyst or higher).")
    _enforce_research_run_limits(user, request, db, workspace_id, limit_per_min=5)
    if not _benchmark_exec_lock.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Another benchmark execution is already running.")
    try:
        out = execute_ablation_suite(split="dev", candidate_budget=budget, seed=seed, save_dir=Path("research/results"))
        write_audit_log(
            db=db,
            action="research.ablation_completed",
            resource_type="ablation",
            workspace_id=workspace_id,
            actor_user_id=user.id,
            details={"budget": budget, "seed": seed},
            ip_address=request.client.host if request.client else None,
        )
        return out
    finally:
        _benchmark_exec_lock.release()
