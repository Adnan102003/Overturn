"""Separately versioned challenge benchmark (overturn_challenge_v2).

Addresses limitations of overturn_indirect_v1 / overturn_smoke_v1:
  - Low / zero lexical overlap indirect exceptions & paraphrases
  - Multi-sentence circulars where the defeating sentence is buried after boilerplate
  - Implicit scope narrowing without identical cohort/unit IDs
  - Adversarially similar hard-negative passages (same domain, explicitly unchanged)
  - Conflicting-authority & temporal/jurisdiction cases
  - Unseen document templates (distinct from v1 training/dev templates)

HONESTY NOTICE: source_type='synthetic_challenge', human_validated=False.
Independent human review is required before treating this as a gold research benchmark.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from research.datasets.generator import BenchmarkBundle, IncomingDoc, QAItem

_CHALLENGE_CASES = [
    {
        "domain": "privacy_gdpr",
        "entity": "records",
        "attribute": "deletion",
        "value": "30 days",
        "scope": "general",
        "question": "How fast must customer erasure requests be fulfilled?",
        "orig_doc": "Privacy Operations Manual: Customer data deletion requests must be completed within 30 days of verified receipt.",
        "orig_ans": "Customer data deletion requests must be completed within 30 days.",
        "inc_title": "Statutory Litigation Freeze Memo",
        "inc_text": (
            "Quarterly housekeeping updates are posted on the intranet. "
            "Notwithstanding general erasure timelines, accounts placed under active court subpoena are exempt from deletion until litigation concludes."
        ),
        "category": "EXCEPTION",
        "is_indirect": True,
        "expected_verdict": "NARROWS",
        "hard_neg": "Privacy Orientation Slide: This informational reminder reviews existing deletion timelines. No policy rule changed; 30 days remains documented.",
        "authority": 0.90,
        "jurisdiction": "global",
    },
    {
        "domain": "aviation_baggage",
        "entity": "passengers",
        "attribute": "baggage",
        "value": "23 kg",
        "scope": "economy",
        "question": "What is the checked luggage weight allowance for economy tickets?",
        "orig_doc": "Carrier Tariff 9.1: Economy fare passengers are permitted one checked bag up to 23 kg without surcharge.",
        "orig_ans": "Economy passengers may check one bag up to 23 kg.",
        "inc_title": "Winter Route Advisory",
        "inc_text": (
            "Check-in counters open three hours prior to departure. "
            "Effective for transpolar winter departures, the revised checked luggage ceiling changes from 23 kg to 18 kg, superseding the standard tariff."
        ),
        "category": "NEW_VALUE",
        "is_indirect": False,
        "expected_verdict": "OVERTURNS",
        "hard_neg": "Staff Training FAQ: Reminders on baggage tagging colors; no change to the existing 23 kg economy allowance.",
        "authority": 0.88,
        "jurisdiction": "global",
    },
    {
        "domain": "software_sla",
        "entity": "enterprise",
        "attribute": "uptime",
        "value": "99.9%",
        "scope": "production",
        "question": "What uptime target is guaranteed under the SaaS SLA?",
        "orig_doc": "Service Level Schedule: Production API deployments carry a guaranteed monthly uptime target of 99.9%.",
        "orig_ans": "Production API deployments guarantee 99.9% monthly uptime.",
        "inc_title": "Sandbox Scope Notice",
        "inc_text": "The monthly availability guarantee applies only to multi-region paid production clusters; staging environments follow a separate schedule.",
        "category": "SCOPE_CHANGE",
        "is_indirect": True,
        "expected_verdict": "NARROWS",
        "hard_neg": "SLA Overview Blog: Reaffirms our existing commitment remains in effect; nothing has changed in the uptime schedule.",
        "authority": 0.85,
        "jurisdiction": "global",
    },
    {
        "domain": "clinical_storage",
        "entity": "vaccines",
        "attribute": "temperature",
        "value": "2-8 C",
        "scope": "cold_chain",
        "question": "At what temperature range must clinic stock be refrigerated?",
        "orig_doc": "Pharmacy SOP 4: Refrigerated stock must remain strictly between 2 C and 8 C during depot storage.",
        "orig_ans": "Clinic refrigerated stock must be stored between 2 C and 8 C.",
        "inc_title": "Stability Addendum",
        "inc_text": "Additionally, newly approved thermal-stable formulations are also eligible for ambient clinic shelving up to 25 C in approved packaging.",
        "category": "NEW_LIST_MEMBER",
        "is_indirect": True,
        "expected_verdict": "EXTENDS",
        "hard_neg": "Cold Chain Inspection Checklist: Log fridge alarms every shift; existing refrigeration SOP remains unchanged.",
        "authority": 0.90,
        "jurisdiction": "global",
    },
    {
        "domain": "open_source_license",
        "entity": "dependencies",
        "attribute": "license",
        "value": "no copyleft",
        "scope": "monorepo",
        "question": "Does the repository include any copyleft-licensed third-party package?",
        "orig_doc": "Supply Chain Audit: Automated review confirmed there is no copyleft dependency included in production builds.",
        "orig_ans": "No copyleft dependency is included in production builds.",
        "inc_title": "BOM Scanner Alert",
        "inc_text": "Security inventory detected a transitive copyleft dependency bundled inside the PDF export microservice image.",
        "category": "COUNTEREXAMPLE",
        "is_indirect": True,
        "expected_verdict": "OVERTURNS",
        "hard_neg": "License FAQ: Informational reminder that our compliance policy prohibits unapproved licenses; no policy rule changed.",
        "authority": 0.85,
        "jurisdiction": "global",
    },
    {
        "domain": "telecom_roaming",
        "entity": "subscribers",
        "attribute": "roaming",
        "value": "5 GB",
        "scope": "international",
        "question": "How much complimentary international roaming data do subscribers receive?",
        "orig_doc": "Mobile Plan Brochure: Postpaid subscribers receive 5 GB of complimentary international roaming data per billing cycle.",
        "orig_ans": "Subscribers receive 5 GB of international roaming data per cycle.",
        "inc_title": "Unverified Community Forum Post",
        "inc_text": "Updated rumor says international roaming data now requires 1 GB cap instead of 5 GB, superseding old plans.",
        "category": "CONFLICTING_AUTHORITY",
        "is_indirect": True,
        "expected_verdict": "UNCERTAIN",
        "hard_neg": "Billing Tips: Turn off background app refresh while traveling; existing roaming terms remain unchanged.",
        "authority": 0.25,  # Low authority vs 0.85 official brochure -> should trigger UNCERTAIN!
        "jurisdiction": "global",
    },
    {
        "domain": "employment_leave",
        "entity": "employees",
        "attribute": "parental",
        "value": "12 weeks",
        "scope": "full_time",
        "question": "How many weeks of paid parental leave are offered?",
        "orig_doc": "Employee Handbook EU: Full-time staff receive 12 weeks of paid parental leave following birth or adoption.",
        "orig_ans": "Full-time employees receive 12 weeks of paid parental leave.",
        "inc_title": "Regional Addendum (US Subsidiary)",
        "inc_text": "Effective next quarter, the paid parental leave benefit is changed to 8 weeks, replacing the earlier 12 weeks rule.",
        "category": "JURISDICTION_CONFLICT",
        "is_indirect": True,
        "expected_verdict": "UNCERTAIN",
        "hard_neg": "Benefits Newsletter: Welcome to our new HR portal! Existing handbook guidance remains documented.",
        "authority": 0.85,
        "jurisdiction": "US",  # Jurisdiction mismatch vs EU -> UNCERTAIN!
    },
    {
        "domain": "academic_grants",
        "entity": "researchers",
        "attribute": "filing",
        "value": "14 days",
        "scope": "travel",
        "question": "How many days after returning must grant expense receipts be filed?",
        "orig_doc": "Grant Office Guide: Researchers must submit itemized expense receipts within 14 days of trip completion.",
        "orig_ans": "Researchers must file expense receipts within 14 days of returning.",
        "inc_title": "Fieldwork Waiver Directive",
        "inc_text": "Special case waiver: Expeditions operating without reliable internet may submit receipts within 45 days under an approved exception.",
        "category": "EXCEPTION",
        "is_indirect": True,
        "expected_verdict": "NARROWS",
        "hard_neg": "Receipt Scanning Tip: Use PDF format for legibility; training FAQ states no policy figure changed.",
        "authority": 0.90,
        "jurisdiction": "global",
    },
    {
        "domain": "cloud_iam",
        "entity": "engineers",
        "attribute": "token",
        "value": "24 hours",
        "scope": "production",
        "question": "How long do temporary CLI credentials stay valid?",
        "orig_doc": "IAM Policy 3.4: Temporary engineer CLI session tokens expire after 24 hours.",
        "orig_ans": "Temporary CLI session tokens stay valid for 24 hours.",
        "inc_title": "Zero-Trust Hardening Bulletin",
        "inc_text": "IAM Policy 3.4 is revised and now requires temporary CLI session credentials to expire after 4 hours instead of 24 hours.",
        "category": "NEW_VALUE",
        "is_indirect": False,
        "expected_verdict": "OVERTURNS",
        "hard_neg": "DevOps Tip: Refresh your CLI token before long deploys. Existing 24 hours guidance remains documented.",
        "authority": 0.92,
        "jurisdiction": "global",
    },
    {
        "domain": "library_loans",
        "entity": "patrons",
        "attribute": "loan",
        "value": "21 days",
        "scope": "general",
        "question": "How long may patrons borrow circulating books?",
        "orig_doc": "Circulation Rules: Registered patrons may borrow standard print monographs for 21 days.",
        "orig_ans": "Patrons may borrow standard print books for 21 days.",
        "inc_title": "Reserve Shelf Policy",
        "inc_text": "Course-reserve textbooks are excluded from standard borrowing and limited strictly to 3-hour in-building checkout, notwithstanding general loan terms.",
        "category": "EXCEPTION",
        "is_indirect": True,
        "expected_verdict": "NARROWS",
        "hard_neg": "Library Orientation: Renewals can be requested online; no change to the 21 days loan rule.",
        "authority": 0.85,
        "jurisdiction": "global",
    },
]

_NOISE_DOCS = [
    ("Elevator Maintenance", "Passenger elevator #2 in the east atrium will undergo scheduled cable inspection on Saturday morning."),
    ("Coffee Bar Hours", "The lobby espresso bar extends weekday closing time to 17:30 during summer term."),
    ("Bicycle Tune-Up Day", "Complimentary brake and tire safety checks will be hosted outside Building A next Thursday."),
    ("Badge Photo Retakes", "Optional replacement portrait photos for building ID cards are available in Room 104 every Friday."),
    ("Recycling Signage", "New compost and paper sorting bins have been placed adjacent to all second-floor breakrooms."),
    ("Courtyard Planting", "Facilities will install drought-tolerant shrubs along the south walkway over the weekend."),
]


def generate_challenge_benchmark(
    name: str = "overturn_challenge_v2",
    seed: int = 2026,
    noise_multiplier: int = 12,
) -> BenchmarkBundle:
    """Generate the challenge benchmark with unseen templates, multi-sentence docs, authority & jurisdiction conflicts."""
    rng = random.Random(seed)
    qa_items: list[QAItem] = []
    incoming_docs: list[IncomingDoc] = []

    for idx, spec in enumerate(_CHALLENGE_CASES):
        qa_id = f"ch_aff_{idx:03d}"
        inc_id = f"ch_inc_aff_{idx:03d}"
        qa_items.append(
            QAItem(
                id=qa_id,
                split="challenge",
                domain=spec["domain"],
                doc_id=f"ch_orig_{idx:03d}",
                question=spec["question"],
                original_doc=spec["orig_doc"],
                original_answer=spec["orig_ans"],
                entity=spec["entity"],
                attribute=spec["attribute"],
                value=spec["value"],
                scope=spec["scope"],
                authority=0.85,
                jurisdiction="EU" if spec["category"] == "JURISDICTION_CONFLICT" else "global",
                is_affected=True,
                category=spec["category"],
                is_indirect=spec["is_indirect"],
                expected_verdict=spec["expected_verdict"],
                defeating_doc_id=inc_id,
            )
        )
        incoming_docs.append(
            IncomingDoc(
                id=inc_id,
                title=spec["inc_title"],
                text=spec["inc_text"],
                source_type="circular",
                authority=spec["authority"],
                jurisdiction=spec["jurisdiction"],
                is_same_source_edit=False,
                target_qa_id=qa_id,
                category=spec["category"],
                is_indirect=spec["is_indirect"],
                expected_verdict=spec["expected_verdict"],
            )
        )
        # Paired adversarial hard-negative document sharing the exact domain vocabulary
        incoming_docs.append(
            IncomingDoc(
                id=f"ch_hneg_{idx:03d}",
                title=f"Hard Negative ({spec['domain']})",
                text=spec["hard_neg"],
                source_type="faq",
                authority=0.60,
                jurisdiction="global",
                category="HARD_NEGATIVE",
            )
        )

    for j in range(len(_NOISE_DOCS) * noise_multiplier):
        title, body = _NOISE_DOCS[j % len(_NOISE_DOCS)]
        incoming_docs.append(
            IncomingDoc(
                id=f"ch_noise_{j:03d}",
                title=f"{title} #{j:03d}",
                text=body,
                source_type="bulletin",
                authority=0.40,
                category="UNRELATED",
            )
        )

    rng.shuffle(incoming_docs)
    checksum = hashlib.sha256(
        json.dumps([q.id for q in qa_items] + [d.id for d in incoming_docs], sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]

    return BenchmarkBundle(
        name=name,
        version="2.0.0",
        seed=seed,
        is_frozen=True,
        source_type="synthetic_challenge",
        human_validated=False,
        qa_items=qa_items,
        incoming_docs=incoming_docs,
        checksum=checksum,
    )


def save_challenge_benchmark(out_path: Path | None = None) -> Path:
    bundle = generate_challenge_benchmark()
    target = out_path or (Path(__file__).resolve().parent / "challenge" / "overturn_challenge_v2.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(bundle.to_dict(), indent=2), encoding="utf-8")
    return target
