"""Comprehensive final release audit: static scan, 5x5 matrix, scaling RSS & compute overhead."""

from __future__ import annotations

import ast
import json
import pathlib
import re
import tempfile
import time

from apps.api.config import Settings
from apps.api.main import create_app
from packages.claims.extractor import persist_claims_for_answer
from packages.core.adapters.deterministic import HeuristicNLIAdapter
from packages.core.adapters.factory import build_adapters
from packages.core.db import dispose_engine, get_session_factory, init_db
from packages.core.enums import DefeaterType, Verdict
from packages.core.memory import get_process_memory_mb
from packages.core.models import Answer, Question, Workspace
from packages.defeaters.compiler import compile_defeaters_for_claim
from packages.defeaters.index import index_defeaters_for_claim
from packages.defeaters.reverse_retrieval import reverse_retrieve_for_chunk
from packages.ingestion.pipeline import ingest_document_content
from packages.verifier.engine import verify_evidence_against_claim


def static_audit() -> dict:
    root = pathlib.Path(".")
    py_files = [p for p in root.rglob("*.py") if ".venv" not in p.parts and "__pycache__" not in p.parts]
    syntax_errors = []
    todo_hits = []
    bare_excepts = []
    for p in py_files:
        text = p.read_text(encoding="utf-8", errors="ignore")
        try:
            ast.parse(text)
        except SyntaxError as exc:
            syntax_errors.append({"file": str(p), "error": str(exc)})
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(r"\b(TODO|FIXME|HACK|XXX)\b", line):
                todo_hits.append({"file": str(p), "line": i, "text": line.strip()[:100]})
            if re.match(r"^\s*except\s*:\s*$", line):
                bare_excepts.append({"file": str(p), "line": i})

    html = pathlib.Path("apps/web/standalone/index.html").read_text(encoding="utf-8")
    onclicks = set(re.findall(r'onclick="([a-zA-Z_][a-zA-Z0-9_]*)\(', html))
    onsubmits = set(re.findall(r'onsubmit="([a-zA-Z_][a-zA-Z0-9_]*)\(', html))
    defined_fns = set(re.findall(r"(?:async\s+)?function\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", html))
    missing_handlers = sorted(fn for fn in (onclicks | onsubmits) if fn not in defined_fns and fn != "api")

    # Cross-check OpenAPI routes
    app = create_app(Settings(operating_mode="lightweight_demo"))
    paths = set(app.openapi()["paths"].keys())
    raw_calls = sorted(set(re.findall(r"api\([`\"'](/[^?`\"']+)", html)))
    missing_routes = []
    for call in raw_calls:
        norm = re.sub(r"\$\{[^}]+\}", "X", call)
        full = "/api/v1" + norm
        # Expand alerts/{id}/{action} explicitly
        if full == "/api/v1/workspaces/X/alerts/X/X":
            ok = (
                "/api/v1/workspaces/{workspace_id}/alerts/{alert_id}/acknowledge" in paths
                and "/api/v1/workspaces/{workspace_id}/alerts/{alert_id}/dismiss" in paths
            )
        else:
            ok = any(re.fullmatch(re.sub(r"\{[^}]+\}", r"[^/]+", p), full) for p in paths)
        if not ok:
            missing_routes.append(full)

    return {
        "python_files_scanned": len(py_files),
        "syntax_errors": syntax_errors,
        "todo_hits": todo_hits,
        "bare_excepts": bare_excepts,
        "ui_defined_functions": len(defined_fns),
        "ui_event_handlers_checked": len(onclicks | onsubmits),
        "ui_missing_handlers": missing_handlers,
        "openapi_paths": len(paths),
        "ui_api_calls_checked": len(raw_calls),
        "ui_missing_routes": missing_routes,
    }


def defeater_and_verdict_matrix() -> dict:
    compiled = compile_defeaters_for_claim(
        "Students must maintain 75% attendance to appear in examinations.",
        entity="students",
        attribute="attendance",
        value="75%",
        scope="general",
    )
    compiled_types = sorted({d.defeater_type for d in compiled})
    expected_types = sorted(t.value for t in DefeaterType)

    nli = HeuristicNLIAdapter()
    claim = "Students must maintain 75% attendance to appear in examinations."
    verdict_cases = [
        ("OVERTURNS", "Updated regulation supersedes the prior rule and now requires 80% attendance.", 0.85, 0.90, "global", "global"),
        ("NARROWS", "Students with approved medical exemptions may appear in examinations with 65% attendance.", 0.85, 0.90, "global", "global"),
        ("EXTENDS", "Additionally, newly approved elite athletes are also eligible for the flexible attendance roster.", 0.85, 0.90, "global", "global"),
        ("UNRELATED", "The campus cafeteria serves roasted pumpkin soup every Wednesday.", 0.85, 0.40, "global", "global"),
        ("UNCERTAIN", "Updated regulation supersedes the prior rule and now requires 80% attendance.", 0.90, 0.85, "EU", "US"),
    ]
    results = []
    for expected, ev, oa, na, oj, nj in verdict_cases:
        out = verify_evidence_against_claim(
            claim, ev, nli_adapter=nli,
            original_authority=oa, new_authority=na,
            original_jurisdiction=oj, new_jurisdiction=nj,
        )
        results.append({
            "expected": expected,
            "actual": out.verdict,
            "tier": out.verification_tier,
            "confidence": out.confidence,
            "passed": out.verdict == expected,
        })

    return {
        "defeater_types_compiled": compiled_types,
        "all_5_defeater_types_present": compiled_types == expected_types,
        "verdict_cases": results,
        "all_5_verdicts_passed": all(r["passed"] for r in results),
    }


def scaling_and_compute_profile() -> list[dict]:
    tiers = [(10, 5), (50, 25), (100, 50)]
    adapters = build_adapters(operating_mode="lightweight_demo")
    rows = []

    for n_docs, n_ans in tiers:
        with tempfile.TemporaryDirectory() as td:
            db_url = f"sqlite:///{(pathlib.Path(td) / 'scale.db').as_posix()}"
            init_db(db_url)
            try:
                with get_session_factory(db_url)() as db:
                    ws = Workspace(name=f"scale-{n_docs}", slug=f"scale-{n_docs}")
                    db.add(ws)
                    db.flush()

                    # 1. Ingest + SQLite FTS5 indexing
                    t_ing0 = time.perf_counter()
                    chunks_all = []
                    docs_all = []
                    for i in range(n_docs):
                        body = f"Policy rule {i}: Standard group G{i:03d} must retain encrypted logs for {30 + (i % 6) * 15} days under standard schedule."
                        ing = ingest_document_content(
                            db=db,
                            workspace_id=ws.id,
                            title=f"Policy {i}",
                            filename=f"policy_{i}.txt",
                            raw_bytes=body.encode("utf-8"),
                            embedding_adapter=adapters.embedding,
                        )
                        docs_all.append(ing.document)
                        chunks_all.extend(ing.chunks)
                    ingest_ms = round((time.perf_counter() - t_ing0) * 1000, 1)

                    # 2. Claim extraction + defeater compilation
                    t_comp0 = time.perf_counter()
                    total_defeaters = 0
                    for j in range(n_ans):
                        q = Question(workspace_id=ws.id, text=f"Retention period for group G{j:03d}?")
                        db.add(q)
                        db.flush()
                        a = Answer(
                            workspace_id=ws.id,
                            question_id=q.id,
                            text=f"Group G{j:03d} must retain encrypted logs for {30 + (j % 6) * 15} days.",
                            original_text=f"Group G{j:03d} must retain encrypted logs for {30 + (j % 6) * 15} days.",
                        )
                        db.add(a)
                        db.flush()
                        claims = persist_claims_for_answer(db, ws.id, a, adapters.embedding, adapters.llm)
                        for cl in claims:
                            total_defeaters += len(index_defeaters_for_claim(db, ws.id, cl, adapters.embedding, adapters.llm))
                    compile_ms = round((time.perf_counter() - t_comp0) * 1000, 1)

                    # 3. Incoming update -> reverse retrieval + verification cost
                    upd_ing = ingest_document_content(
                        db=db,
                        workspace_id=ws.id,
                        title="Exemption Update",
                        filename="upd.txt",
                        raw_bytes=b"Legal hold circular: Group G000 is exempt from standard retention purge and must retain encrypted logs indefinitely.",
                        embedding_adapter=adapters.embedding,
                    )
                    t_ret0 = time.perf_counter()
                    rev = reverse_retrieve_for_chunk(db, ws.id, upd_ing.document, upd_ing.chunks[0], adapters.embedding, budget_per_chunk=10)
                    retrieval_ms = round((time.perf_counter() - t_ret0) * 1000, 2)

                    t_ver0 = time.perf_counter()
                    for cand in rev.candidates:
                        verify_evidence_against_claim(
                            f"Group G000 must retain encrypted logs for 30 days.",
                            upd_ing.chunks[0].text,
                            nli_adapter=adapters.nli,
                            llm_adapter=adapters.llm,
                        )
                    verify_ms = round((time.perf_counter() - t_ver0) * 1000, 2)
                    db.commit()

                mem = get_process_memory_mb()
                rows.append({
                    "docs": n_docs,
                    "answers": n_ans,
                    "defeaters_indexed": total_defeaters,
                    "ingest_and_fts5_ms": ingest_ms,
                    "claim_and_defeater_compile_ms": compile_ms,
                    "reverse_retrieval_ms": retrieval_ms,
                    "candidates_returned": len(rev.candidates),
                    "verification_ms": verify_ms,
                    "rss_mb": mem["rss_mb"],
                    "peak_working_set_mb": mem["peak_working_set_mb"],
                })
            finally:
                dispose_engine(db_url)
    return rows


def main() -> None:
    report = {
        "static_audit": static_audit(),
        "defeater_and_verdict_matrix": defeater_and_verdict_matrix(),
        "scaling_profile": scaling_and_compute_profile(),
    }
    out_path = pathlib.Path("research/results/final_release_audit_metrics.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
