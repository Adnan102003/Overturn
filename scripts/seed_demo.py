"""Reproducible standalone local demonstration script (synthetic policy data)."""

from __future__ import annotations

import json

from apps.api.config import load_settings
from apps.api.services.bootstrap import run_synthetic_demo_into_workspace, seed_roles_and_defaults
from packages.core.adapters.factory import build_adapters
from packages.core.db import get_session_factory, init_db
from packages.core.models import Alert, Answer, Claim, Defeater, Workspace
from sqlalchemy import select


def main() -> None:
    settings = load_settings()
    init_db(settings.database_url)
    adapters = build_adapters(
        operating_mode=settings.operating_mode,
        embedding_dim=settings.embedding_dim,
        ollama_base_url=settings.ollama_base_url,
        ollama_llm_model=settings.ollama_llm_model,
    )
    factory = get_session_factory(settings.database_url)
    with factory() as db:
        seed_roles_and_defaults(db, operating_mode=adapters.operating_mode)
        ws = db.execute(select(Workspace).where(Workspace.slug == "overturn-demo")).scalar_one_or_none()
        if ws is None:
            ws = Workspace(
                name="Overturn Synthetic Demo",
                slug="overturn-demo",
                description="Illustrative synthetic demonstration workspace (not real institutional policies).",
            )
            db.add(ws)
            db.flush()

        result = run_synthetic_demo_into_workspace(db, ws, None, adapters)
        alerts = db.execute(select(Alert).where(Alert.workspace_id == ws.id)).scalars().all()
        db.commit()

    print("=== OVERTURN SYNTHETIC DEMO COMPLETE ===")
    print(f"Operating Mode: {adapters.operating_mode} (is_real_ai={adapters.llm.metadata.is_real_ai})")
    print(json.dumps(result, indent=2))
    print(f"\nGenerated Alerts ({len(alerts)}):")
    for a in alerts:
        print(f"  - [{a.verdict}] ({a.confidence:.2f}) {a.title}")
        print(f"      Old Claim: {a.old_claim_text}")
        print(f"      New Evid : {a.new_evidence_text[:140]}...")


if __name__ == "__main__":
    main()
