"""CPU-friendly deterministic / lexical-semantic adapters for local & test modes.

IMPORTANT: These adapters do NOT perform neural LLM inference. Every output created
by them is explicitly tagged with is_real_ai=False and the active operating mode
so the UI, API, and research reports never misrepresent deterministic output as
real neural inference.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from collections import Counter
from typing import Any

from packages.core.adapters.base import (
    AdapterMetadata,
    EmbeddingAdapter,
    LLMAdapter,
    LLMResponse,
    NLIAdapter,
)

# Domain-general policy/compliance/legal/operational synonym & concept groups.
_CONCEPT_GROUPS: list[set[str]] = [
    {"exempt", "exemption", "waive", "waiver", "exception", "except", "carveout", "unless", "excluded", "override", "derogation", "notwithstanding", "bypass"},
    {"notice", "termination", "terminate", "end", "ended", "cancel", "cancellation", "resign", "resignation", "severance", "period", "warning", "exit", "dismissal"},
    {"contractor", "vendor", "consultant", "freelancer", "supplier", "engagement", "external", "third-party", "retainer", "advisor"},
    {"grant", "grant-funded", "funded", "sponsored", "fellowship", "stipend", "scholarship", "disbursement"},
    {"medical", "health", "illness", "hospital", "doctor", "clinical", "sick", "disability", "accommodation", "caregiver"},
    {"attendance", "present", "presence", "absence", "absent", "exam", "examination", "exams", "assessment", "semester", "lab"},
    {"require", "required", "must", "mandatory", "minimum", "threshold", "least", "obligatory", "shall", "baseline"},
    {"allow", "allowed", "may", "permitted", "eligible", "authorize", "authorized", "can", "entitlement", "flexible"},
    {"prohibit", "prohibited", "forbidden", "banned", "never", "no", "none", "not", "ineligible"},
    {"limit", "cap", "maximum", "max", "ceiling", "exceed", "capped", "indemnity"},
    {"deadline", "due", "window", "days", "day", "weeks", "week", "months", "month", "years", "year", "probation", "duration"},
    {"approve", "approval", "approved", "sign-off", "signoff", "consent", "permission", "clearance", "authorization"},
    {"fee", "cost", "price", "rate", "charge", "reimbursement", "budget", "expense", "salary", "pay", "lodging", "hotel", "voucher", "invoice"},
    {"remote", "hybrid", "onsite", "office", "telework", "wfh", "location", "workplace"},
    {"security", "encryption", "encrypted", "mfa", "authentication", "password", "access", "data", "privacy", "retention", "retain", "retained", "archive", "archival", "backup", "backups", "storage", "snapshot", "purge", "logs"},
    {"policy", "circular", "guideline", "regulation", "rule", "directive", "amendment", "memo", "bulletin", "statute", "clause", "addendum", "annex"},
    {"student", "learner", "candidate", "undergraduate", "postgraduate", "graduate", "scholar", "cohort", "athlete"},
    {"employee", "staff", "worker", "personnel", "team", "full-time", "part-time", "intern", "probation", "role", "roles"},
    {"region", "jurisdiction", "country", "state", "eu", "us", "uk", "domestic", "international", "emea", "apac", "overseas"},
    {"list", "include", "includes", "including", "eligible", "supported", "approved", "added", "also", "roster", "category", "categories", "option", "options", "newly", "additionally"},
    {"effective", "supersede", "supersedes", "replace", "replaces", "repeal", "revoke", "amended", "revised", "updated", "changed"},
    {"indemnity", "liability", "clause", "agreement", "contract", "recovery", "addendum"},
    {"delete", "deletion", "erasure", "erase", "purge", "remove", "removal", "expunge", "account", "accounts", "customer"},
]

# Generic modal/meta concepts (e.g., must/required, policy/circular, exempt/exception)
# that should NOT by themselves establish topical grounding between unrelated domains.
GENERIC_CONCEPT_IDS: frozenset[str] = frozenset(
    f"__concept_{i}" for i in (0, 6, 7, 8, 9, 10, 11, 15, 19, 20)
)

_WORD_TO_CONCEPTS: dict[str, list[str]] = {}
for _idx, _group in enumerate(_CONCEPT_GROUPS):
    for _term in _group:
        _WORD_TO_CONCEPTS.setdefault(_term, []).append(f"__concept_{_idx}")

_STOPWORDS = frozenset(
    {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "by",
        "at", "from", "as", "is", "are", "was", "were", "be", "been", "being", "that",
        "this", "these", "those", "it", "its", "their", "them", "they", "which", "who",
        "whom", "whose", "what", "when", "where", "how", "why", "if", "then", "than",
        "into", "over", "under", "about", "any", "all", "some", "such", "do", "does",
        "did", "has", "have", "had", "will", "would", "could", "should", "shall",
    }
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9\-_%/.]*")


def tokenize(text: str, keep_stopwords: bool = False) -> list[str]:
    """Tokenize text while also expanding hyphenated compounds (e.g. remote-eligible -> remote, eligible)."""
    out: list[str] = []
    for m in _TOKEN_RE.finditer(text or ""):
        raw = m.group(0).lower().strip(".,;:!?()[]\"'")
        if not raw:
            continue
        if keep_stopwords or (raw not in _STOPWORDS and len(raw) > 1):
            out.append(raw)
        if "-" in raw:
            for part in raw.split("-"):
                part = part.strip(".,;:!?()[]\"'")
                if part and (keep_stopwords or (part not in _STOPWORDS and len(part) > 1)):
                    if part != raw:
                        out.append(part)
    return out


def stem_simple(token: str) -> str:
    if len(token) <= 4:
        return token
    for suffix in ("ation", "ment", "ness", "able", "ible", "ing", "ed", "ies", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            if suffix == "ies":
                return token[:-3] + "y"
            return token[: -len(suffix)]
    return token


def concept_ids_for_tokens(tokens: list[str]) -> set[str]:
    concepts: set[str] = set()
    for t in tokens:
        concepts.update(_WORD_TO_CONCEPTS.get(t, []))
        concepts.update(_WORD_TO_CONCEPTS.get(stem_simple(t), []))
    return concepts


def _hash_feature(feature: str, dim: int) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    bucket = val % dim
    sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
    return bucket, sign


class LocalHashEmbeddingAdapter(EmbeddingAdapter):
    """Deterministic signed-hash dense embedder over words, stems, bigrams, char n-grams & concepts.

    Zero external downloads, <5 MB RAM, reproducible across machines.
    """

    def __init__(self, dimension: int = 384, operating_mode: str = "lightweight_demo") -> None:
        self.dimension = max(64, dimension)
        self._mode = operating_mode

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="local_hash_tfidf",
            model_name=f"hash-ngram-concept-{self.dimension}-v2",
            operating_mode=self._mode,
            is_real_ai=False,
            dimension=self.dimension,
            notes="CPU-only deterministic feature-hashed embedder with concept bridging (not a neural transformer).",
        )

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        raw_tokens = tokenize(text, keep_stopwords=False)
        if not raw_tokens:
            return vec

        stems = [stem_simple(t) for t in raw_tokens]
        features: Counter[str] = Counter()
        for t, s in zip(raw_tokens, stems):
            features[f"w:{t}"] += 1.4
            features[f"s:{s}"] += 1.2
            for concept in _WORD_TO_CONCEPTS.get(t, []):
                features[f"c:{concept}"] += 1.15
            for concept in _WORD_TO_CONCEPTS.get(s, []):
                features[f"c:{concept}"] += 0.75
            if any(ch.isdigit() for ch in t):
                features[f"n:{t}"] += 1.6
            if len(t) >= 4:
                for i in range(len(t) - 3):
                    features[f"g4:{t[i:i+4]}"] += 0.25

        for i in range(len(stems) - 1):
            features[f"bg:{stems[i]}_{stems[i+1]}"] += 0.8

        for feat, count in features.items():
            weight = 1.0 + math.log(count) if count > 1 else count
            idx, sign = _hash_feature(feat, self.dimension)
            vec[idx] += sign * weight

        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [round(x / norm, 6) for x in vec]
        return vec

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(t) for t in texts]


class DeterministicLLMAdapter(LLMAdapter):
    """Extractive / template-grounded local responder used when Ollama is unavailable.

    Always labels outputs honestly as deterministic non-LLM synthesis.
    """

    def __init__(self, operating_mode: str = "lightweight_demo") -> None:
        self._mode = operating_mode

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="deterministic_local",
            model_name="extractive-grounded-v1",
            operating_mode=self._mode,
            is_real_ai=False,
            notes="Extractive deterministic responder (no neural LLM weights loaded).",
        )

    def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.0,
        json_mode: bool = False,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        snippet = prompt.strip()
        if len(snippet) > 480:
            snippet = snippet[:480] + "..."
        latency_ms = round((time.perf_counter() - t0) * 1000, 3)
        return LLMResponse(
            text=snippet,
            model_name=self.metadata.model_name,
            tokens_in=max(1, len(prompt.split())),
            tokens_out=max(1, len(snippet.split())),
            latency_ms=latency_ms,
            is_real_ai=False,
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "provider": self.metadata.provider,
            "model": self.metadata.model_name,
            "is_real_ai": False,
            "operating_mode": self._mode,
        }


class HeuristicNLIAdapter(NLIAdapter):
    """Rule + lexical + concept + numeric contrast NLI scorer for lightweight local verification."""

    _NEG_CUES = frozenset(
        {"not", "never", "no", "none", "neither", "prohibited", "forbidden", "banned", "ineligible", "revoked", "repealed", "rescinded"}
    )
    _EXCEPTION_CUES = frozenset(
        {"except", "exception", "exempt", "exemption", "unless", "waive", "waiver", "notwithstanding", "however", "carve-out", "carveout", "provided", "subject"}
    )
    _NUM_RE = re.compile(r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*(%|percent|days?|weeks?|months?|years?|hours?|usd|eur|gbp|\$|€|£)?\b", re.IGNORECASE)

    def __init__(self, operating_mode: str = "lightweight_demo") -> None:
        self._mode = operating_mode

    @property
    def metadata(self) -> AdapterMetadata:
        return AdapterMetadata(
            provider="heuristic_nli",
            model_name="lexical-concept-nli-v2",
            operating_mode=self._mode,
            is_real_ai=False,
            notes="Deterministic heuristic NLI scorer using concept overlap, negation polarity, exception cues, and numeric delta.",
        )

    def score_pair(self, premise: str, hypothesis: str) -> dict[str, float]:
        p_toks = tokenize(premise)
        h_toks = tokenize(hypothesis)
        if not p_toks or not h_toks:
            return {"entailment": 0.0, "contradiction": 0.0, "neutral": 1.0}

        p_set, h_set = set(p_toks), set(h_toks)
        p_stems = {stem_simple(t) for t in p_set}
        h_stems = {stem_simple(t) for t in h_set}
        overlap = len(p_stems & h_stems) / max(1, min(len(p_stems), len(h_stems)))

        p_concepts = concept_ids_for_tokens(p_toks)
        h_concepts = concept_ids_for_tokens(h_toks)
        concept_overlap = (
            len(p_concepts & h_concepts) / max(1, min(len(p_concepts), len(h_concepts)))
            if (p_concepts and h_concepts)
            else 0.0
        )

        p_neg = bool(p_set & self._NEG_CUES)
        h_neg = bool(h_set & self._NEG_CUES)
        p_exc = bool(p_set & self._EXCEPTION_CUES)

        p_nums = {(m.group(1).replace(",", ""), (m.group(2) or "").lower()) for m in self._NUM_RE.finditer(premise)}
        h_nums = {(m.group(1).replace(",", ""), (m.group(2) or "").lower()) for m in self._NUM_RE.finditer(hypothesis)}
        numeric_conflict = bool(p_nums and h_nums and p_nums != h_nums and (overlap >= 0.22 or concept_overlap >= 0.30))

        polarity_conflict = (p_neg != h_neg) and (overlap >= 0.28 or concept_overlap >= 0.40)

        if numeric_conflict:
            contra = min(0.95, 0.55 + 0.35 * max(overlap, concept_overlap))
            ent = 0.05
        elif p_exc and (overlap >= 0.18 or concept_overlap >= 0.28):
            contra = min(0.90, 0.50 + 0.35 * max(overlap, concept_overlap))
            ent = 0.10
        elif polarity_conflict:
            contra = min(0.90, 0.52 + 0.32 * max(overlap, concept_overlap))
            ent = 0.08
        elif overlap >= 0.72:
            ent = min(0.92, 0.45 + 0.45 * overlap)
            contra = 0.05
        else:
            ent = 0.15 * overlap
            contra = 0.12 * max(overlap, concept_overlap)

        neutral = max(0.0, 1.0 - ent - contra)
        total = ent + contra + neutral
        return {
            "entailment": round(ent / total, 4),
            "contradiction": round(contra / total, 4),
            "neutral": round(neutral / total, 4),
        }
