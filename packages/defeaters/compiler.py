"""Typed Defeater Compiler converting atomic claims into indexed defeat conditions.

IMPORTANT: Generated defeaters are HYPOTHETICAL trigger conditions, NEVER verified facts.
They are stored in dedicated defeater tables separate from the knowledge base.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from packages.core.adapters.base import LLMAdapter
from packages.core.adapters.deterministic import tokenize
from packages.core.enums import DefeaterType
from packages.security.sanitize import fence_untrusted_text, sha256_text


@dataclass
class CompiledDefeater:
    defeater_type: str
    condition_text: str
    hypothetical_evidence: str
    entity_key: str
    attribute_key: str
    scope_key: str
    keywords: list[str]
    searchable_text: str
    priority: float
    content_hash: str
    compiler_model: str
    compilation_cost: dict[str, Any] = field(default_factory=dict)


def _expand_keywords(base_tokens: list[str], defeater_type: str) -> list[str]:
    extra: dict[str, list[str]] = {
        DefeaterType.NEW_VALUE.value: ["revised", "updated", "changed", "amended", "new", "replaced", "supersedes", "now"],
        DefeaterType.EXCEPTION.value: ["exempt", "exemption", "exception", "waiver", "waive", "unless", "notwithstanding", "medical", "approved", "special", "grant-funded", "carve-out", "may"],
        DefeaterType.SCOPE_CHANGE.value: ["applies", "only", "region", "jurisdiction", "category", "tier", "effective", "extended", "restricted", "department", "eligible", "cohort"],
        DefeaterType.NEW_LIST_MEMBER.value: ["added", "also", "includes", "including", "new", "eligible", "approved", "expanded", "additional", "list", "member"],
        DefeaterType.COUNTEREXAMPLE.value: ["however", "contradicts", "contrary", "found", "clause", "violates", "does", "prohibited", "contains", "instance", "case"],
    }
    seen: list[str] = []
    for tok in base_tokens + extra.get(defeater_type, []):
        t = tok.lower().strip()
        if t and len(t) > 1 and t not in seen:
            seen.append(t)
    return seen[:28]


def _build_searchable(condition: str, hypothetical: str, entity: str, attr: str, scope: str, keywords: list[str]) -> str:
    return " | ".join(
        part
        for part in [
            condition,
            hypothetical,
            f"entity:{entity}" if entity else "",
            f"attribute:{attr}" if attr else "",
            f"scope:{scope}" if scope else "",
            " ".join(keywords),
        ]
        if part
    )


def _compile_deterministic(
    claim_text: str,
    entity: str | None,
    attribute: str | None,
    value: str | None,
    scope: str | None,
    is_negated_or_absence: bool,
) -> list[CompiledDefeater]:
    t0 = time.perf_counter()
    toks = tokenize(claim_text)
    ent = (entity or (toks[0] if toks else "policy")).lower().strip()
    attr = (attribute or (toks[1] if len(toks) > 1 else "rule")).lower().strip()
    scp = (scope or "general").lower().strip()
    val_label = value or "the stated value"
    topic = f"{ent} {attr}".strip()

    specs: list[tuple[str, str, str, float]] = []

    if is_negated_or_absence:
        # From the research PDF: absence answers are the clearest defeater case!
        specs.append(
            (
                DefeaterType.COUNTEREXAMPLE.value,
                f"Any new document stating that {ent} does contain, allow, or include {attr} ({claim_text[:100]}).",
                f"A newly added document or clause demonstrates the presence of {attr} for {ent}, contradicting the prior absence claim.",
                0.98,
            )
        )
        specs.append(
            (
                DefeaterType.NEW_LIST_MEMBER.value,
                f"A new item, clause, or category added under {topic} that previously had none.",
                f"An updated registry or policy now lists an active {attr} entry applicable to {ent}.",
                0.90,
            )
        )

    # 1. NEW_VALUE
    specs.append(
        (
            DefeaterType.NEW_VALUE.value,
            f"A rule, amendment, or policy that changes the {attr} value for {ent} away from {val_label}.",
            f"Revised guidance states a different {attr} threshold or requirement for {ent} than {val_label}, superseding the earlier figure.",
            0.94 if value else 0.78,
        )
    )
    # 2. EXCEPTION
    specs.append(
        (
            DefeaterType.EXCEPTION.value,
            f"A rule that exempts some {ent} category or special case from the {attr} requirement ({val_label}).",
            f"A circular grants an exemption or waiver allowing specific {ent} cases (such as approved medical or grant-funded exemptions) to follow a different {attr}.",
            0.95,
        )
    )
    # 3. SCOPE_CHANGE
    specs.append(
        (
            DefeaterType.SCOPE_CHANGE.value,
            f"A change narrowing or expanding which {ent}, regions, departments, or dates the {attr} rule applies to (current scope: {scp}).",
            f"An amendment limits or extends the applicability of the {attr} policy for {ent} to a different jurisdiction, cohort, or effective date.",
            0.86,
        )
    )
    # 4. NEW_LIST_MEMBER
    specs.append(
        (
            DefeaterType.NEW_LIST_MEMBER.value,
            f"An addition of a new eligible member, option, category, or approved item under {topic}.",
            f"The updated list for {topic} adds a newly approved category or member not mentioned in the previous answer.",
            0.80,
        )
    )
    # 5. COUNTEREXAMPLE (always included if not already added above)
    if not is_negated_or_absence:
        specs.append(
            (
                DefeaterType.COUNTEREXAMPLE.value,
                f"A concrete case, ruling, or clause showing that {claim_text[:110]} does not hold in practice.",
                f"A specific exception, ruling, or updated document directly contradicts the claim about {topic}.",
                0.84,
            )
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
    compiled: list[CompiledDefeater] = []
    seen_hashes: set[str] = set()
    for dtype, cond, hypo, priority in specs:
        kws = _expand_keywords(toks + tokenize(ent) + tokenize(attr), dtype)
        searchable = _build_searchable(cond, hypo, ent, attr, scp, kws)
        chash = sha256_text(f"{dtype}|{cond.lower().strip()}")
        if chash in seen_hashes:
            continue
        seen_hashes.add(chash)
        compiled.append(
            CompiledDefeater(
                defeater_type=dtype,
                condition_text=cond,
                hypothetical_evidence=hypo,
                entity_key=ent[:150],
                attribute_key=attr[:150],
                scope_key=scp[:180],
                keywords=kws,
                searchable_text=searchable,
                priority=priority,
                content_hash=chash,
                compiler_model="deterministic-compiler-v1",
                compilation_cost={
                    "model_calls": 1,
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "latency_ms": elapsed_ms,
                    "is_real_ai": False,
                },
            )
        )
    return compiled


def compile_defeaters_for_claim(
    claim_text: str,
    entity: str | None = None,
    attribute: str | None = None,
    value: str | None = None,
    scope: str | None = None,
    is_negated_or_absence: bool = False,
    llm_adapter: LLMAdapter | None = None,
) -> list[CompiledDefeater]:
    """Compile typed defeaters for a single atomic claim.

    Uses Ollama JSON-mode compilation in real_ai mode, with deterministic validation
    and safe fallback to the CPU compiler.
    """
    if llm_adapter is not None and llm_adapter.metadata.is_real_ai:
        t0 = time.perf_counter()
        valid_types = {dt.value for dt in DefeaterType}
        prompt = (
            "You are the Overturn Defeater Compiler. Given ONE factual claim below, list hypothetical "
            "conditions under which a future document could overturn, narrow, or extend this claim.\n"
            f"{fence_untrusted_text(claim_text, 'CLAIM')}\n"
            f"Metadata: entity={entity}, attribute={attribute}, value={value}, scope={scope}, absence={is_negated_or_absence}\n"
            "Return JSON object {\"defeaters\": [...]} where each item has:\n"
            "- defeater_type: one of NEW_VALUE, EXCEPTION, SCOPE_CHANGE, NEW_LIST_MEMBER, COUNTEREXAMPLE\n"
            "- condition_text: concise description of what a defeating document would say\n"
            "- hypothetical_evidence: one example sentence that would trigger this defeater\n"
            "- entity_key, attribute_key, scope_key: short lowercase keys\n"
            "- keywords: list of trigger keywords\n"
            "- priority: float 0.0-1.0"
        )
        try:
            resp = llm_adapter.generate(prompt, json_mode=True, temperature=0.0)
            payload = json.loads(resp.text)
            items = payload.get("defeaters", payload) if isinstance(payload, dict) else payload
            if isinstance(items, list) and items:
                out: list[CompiledDefeater] = []
                seen: set[str] = set()
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    dtype = str(it.get("defeater_type", "")).upper().strip()
                    if dtype not in valid_types:
                        continue
                    cond = str(it.get("condition_text", "")).strip()
                    if not cond:
                        continue
                    hypo = str(it.get("hypothetical_evidence", "")).strip()
                    ent = str(it.get("entity_key") or entity or "").lower().strip()
                    attr = str(it.get("attribute_key") or attribute or "").lower().strip()
                    scp = str(it.get("scope_key") or scope or "general").lower().strip()
                    kws = [str(k).lower().strip() for k in (it.get("keywords") or []) if str(k).strip()]
                    kws = _expand_keywords(kws + tokenize(claim_text), dtype)
                    chash = sha256_text(f"{dtype}|{cond.lower()}")
                    if chash in seen:
                        continue
                    seen.add(chash)
                    out.append(
                        CompiledDefeater(
                            defeater_type=dtype,
                            condition_text=cond,
                            hypothetical_evidence=hypo,
                            entity_key=ent[:150],
                            attribute_key=attr[:150],
                            scope_key=scp[:180],
                            keywords=kws,
                            searchable_text=_build_searchable(cond, hypo, ent, attr, scp, kws),
                            priority=max(0.1, min(1.0, float(it.get("priority", 0.8)))),
                            content_hash=chash,
                            compiler_model=resp.model_name,
                            compilation_cost={
                                "model_calls": 1,
                                "tokens_in": resp.tokens_in,
                                "tokens_out": resp.tokens_out,
                                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                                "is_real_ai": True,
                            },
                        )
                    )
                if out:
                    return out
        except Exception:
            pass  # Graceful fallback below

    return _compile_deterministic(
        claim_text=claim_text,
        entity=entity,
        attribute=attribute,
        value=value,
        scope=scope,
        is_negated_or_absence=is_negated_or_absence,
    )
