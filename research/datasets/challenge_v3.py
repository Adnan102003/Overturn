"""Larger, separately versioned synthetic challenge benchmark (overturn_challenge_v3).

Design goals:
  - 30 distinct unseen-domain policy/compliance/engineering/legal QA pairs
  - 30 defeating incoming documents (exceptions, low-overlap paraphrases, multi-sentence
    circulars, implicit scope narrowing, new list members, counterexamples, temporal changes,
    conflicting authority, jurisdiction mismatch)
  - 30 paired adversarial hard negatives (same domain vocabulary, explicitly unchanged)
  - 300 operational noise distractors (360 incoming docs total)
  - Zero shared cohort/unit IDs (eliminating v1 shortcut artifacts!)
  - Preserves frozen overturn_smoke_v1 and overturn_challenge_v2 completely untouched.

HONESTY NOTICE: source_type='synthetic_challenge_v3', human_validated=False.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from research.datasets.challenge import _CHALLENGE_CASES, _NOISE_DOCS
from research.datasets.generator import BenchmarkBundle, IncomingDoc, QAItem

_EXTRA_V3_CASES = [
    ("healthcare_billing", "claims", "submission", "90 days", "inpatient",
     "How long do clinics have to file insurer claims?",
     "Billing SOP: Outpatient and inpatient insurer claims must be submitted within 90 days of service.",
     "Clinics must submit insurer claims within 90 days of service.",
     "Medicaid Retroactive Waiver",
     "Pending eligibility audits extend the claim submission window to 180 days under an approved exception.",
     "EXCEPTION", True, "NARROWS", 0.90, "global",
     "Billing Reminder: Double-check CPT codes before upload; existing 90 days filing timeline remains unchanged."),
    ("cyber_patching", "servers", "patch", "72 hours", "critical",
     "How fast must critical CVEs be patched on internet-facing servers?",
     "SecOps Standard: Critical vulnerabilities on public servers must be remediated within 72 hours.",
     "Critical vulnerabilities on public servers must be patched within 72 hours.",
     "Emergency Zero-Day Directive",
     "Security Standard is revised and now requires actively exploited zero-days to be patched within 12 hours instead of 72 hours.",
     "NEW_VALUE", False, "OVERTURNS", 0.95, "global",
     "Patch Digest: Weekly vulnerability summary posted. No policy figure changed; 72 hours remains documented."),
    ("research_ethics", "studies", "consent", "written", "human_subjects",
     "What form of participant consent is required for interviews?",
     "IRB Manual: All human-subject interviews require signed written informed consent before recording.",
     "Interviews require signed written informed consent before recording.",
     "Anonymous Survey Exemption",
     "Exemptions approved by the ethics chair allow verbal recorded consent for anonymous remote fieldwork when signatures are unsafe.",
     "EXCEPTION", True, "NARROWS", 0.88, "global",
     "IRB Newsletter: Submit renewal packets early. Existing written consent rules remain in effect."),
    ("energy_rebates", "homeowners", "rebate", "USD 1200", "heat_pump",
     "What rebate applies to residential heat pump installations?",
     "Utility Rebate Guide: Residential customers qualify for USD 1200 toward certified heat pump installation.",
     "Residential customers receive a USD 1200 rebate for heat pump installations.",
     "Commercial Annex Addition",
     "Additionally, newly approved ground-source geothermal systems and small multi-family duplexes are also eligible for the rebate roster.",
     "NEW_LIST_MEMBER", True, "EXTENDS", 0.85, "global",
     "Efficiency Tips: Clean HVAC filters seasonally. Rebate guidance remains unchanged."),
    ("shipping_cold", "packages", "transit", "48 hours", "perishable",
     "What is the maximum transit window for perishable cold packs?",
     "Logistics Handbook: Perishable biologics parcels must complete transit within 48 hours.",
     "Perishable parcels must complete transit within 48 hours.",
     "Regional Freight Scope Memo",
     "The 48 hours delivery guarantee applies only to continental express lanes; island air cargo follows a separate schedule.",
     "SCOPE_CHANGE", True, "NARROWS", 0.86, "global",
     "Packing Note: Keep gel packs frozen overnight. Training FAQ confirms no policy rule changed."),
    ("warehouse_ppe", "visitors", "helmets", "mandatory", "floor",
     "Must visitors wear hard hats inside the fulfillment center?",
     "Safety Manual: Hard hats are mandatory for every visitor entering active warehouse aisles.",
     "Hard hats are mandatory for all visitors entering warehouse aisles.",
     "Observation Mezzanine Notice",
     "Visitors confined strictly to the glass-enclosed mezzanine walkway are excluded from helmet requirements under an exception.",
     "EXCEPTION", True, "NARROWS", 0.90, "global",
     "Safety Slide: Wear high-visibility vests on docks. Existing helmet rules remain unchanged."),
    ("api_rate_limits", "clients", "quota", "100 requests", "free_tier",
     "How many requests per minute are allowed on the free API tier?",
     "Developer Portal: Free-tier API keys are capped at 100 requests per minute.",
     "Free-tier API keys allow up to 100 requests per minute.",
     "Platform Pricing Revision",
     "Effective next month, the free-tier API quota is updated to 60 requests per minute, superseding the prior 100 requests limit.",
     "NEW_VALUE", False, "OVERTURNS", 0.92, "global",
     "API Blog: Check Retry-After headers when rate-limited. Nothing has changed in tier quotas."),
    ("banking_kyc", "accounts", "review", "annual", "corporate",
     "How often are corporate customer accounts reviewed for KYC?",
     "Compliance Charter: Low-risk corporate accounts undergo annual KYC refresh checks.",
     "Low-risk corporate accounts receive annual KYC refresh reviews.",
     "High-Risk Entity Ruling",
     "An audit inspection revealed high-risk cross-border shell accounts require quarterly review, contradicting annual refresh adequacy.",
     "COUNTEREXAMPLE", True, "OVERTURNS", 0.88, "global",
     "KYC Reminder: Upload valid corporate bylaws; existing annual review schedule remains documented."),
    ("food_safety", "kitchens", "oil", "no trans fats", "menu",
     "Do any cafeteria fryer items contain artificial trans fats?",
     "Nutrition Audit: There is no artificial trans fat ingredient used in any campus cafeteria fryer item.",
     "No cafeteria fryer item contains artificial trans fats.",
     "Vendor Ingredient Disclosure",
     "Supplier batch review discovered trace artificial trans fat oil inside an imported frozen pastry line.",
     "COUNTEREXAMPLE", True, "OVERTURNS", 0.90, "global",
     "Menu Board: Seasonal salad bar rotates weekly. Existing nutrition rules remain unchanged."),
    ("backup_dr", "databases", "rpo", "15 minutes", "tier1",
     "What recovery point objective applies to tier-1 databases?",
     "DR Playbook: Tier-1 transactional databases guarantee a maximum RPO of 15 minutes.",
     "Tier-1 databases guarantee a maximum RPO of 15 minutes.",
     "Cross-Region Replication Scope",
     "The 15 minutes RPO applies only to primary OLTP clusters; analytics warehouses follow a separate schedule.",
     "SCOPE_CHANGE", True, "NARROWS", 0.86, "global",
     "DR Drill Note: Quarterly tabletop scheduled Friday. Existing playbook remains in effect."),
    ("hardware_warranty", "laptops", "warranty", "3 years", "standard",
     "How long is the corporate laptop hardware warranty?",
     "IT Asset Policy: Standard developer laptops carry a 3 years parts-and-labor warranty.",
     "Standard developer laptops carry a 3 years hardware warranty.",
     "Extended Coverage Memo",
     "Also approved under extended coverage are battery swelling replacements and docking stations as newly eligible warranty items.",
     "NEW_LIST_MEMBER", True, "EXTENDS", 0.85, "global",
     "IT Tip: Back up work before servicing. Warranty policy remains unchanged."),
    ("expense_meals", "staff", "meal", "USD 60", "domestic",
     "What is the daily meal allowance during domestic travel?",
     "Finance Policy: Domestic travelers may claim up to USD 60 per day for meals.",
     "Domestic travelers may claim USD 60 per day for meals.",
     "Unofficial Slack Rumor",
     "Unverified chat note claims daily meal allowance changed to USD 95 instead of USD 60.",
     "CONFLICTING_AUTHORITY", True, "UNCERTAIN", 0.25, "global",
     "Expense FAQ: Keep itemized receipts for meals; no policy figure changed."),
    ("education_transfers", "students", "credits", "30 credits", "undergrad",
     "How many transfer credits may undergraduates apply?",
     "Registrar Guide: Undergraduate transfers may apply at most 30 credits toward a degree.",
     "Undergraduates may transfer up to 30 credits toward a degree.",
     "Dual-Degree Articulation Circular",
     "Notwithstanding the general transfer cap, approved partner dual-degree programs allow up to 60 credits under an exemption.",
     "EXCEPTION", True, "NARROWS", 0.90, "global",
     "Advising Slide: Meet your counselor before registration. Existing 30 credits limit remains unchanged."),
    ("software_releases", "builds", "freeze", "Friday", "production",
     "When do routine production deployments freeze?",
     "Release Engineering SOP: Production deploys freeze every Friday after 14:00 local time.",
     "Production deployments freeze every Friday after 14:00.",
     "On-Call Hotfix Notice",
     "Critical customer-impacting security hotfixes may bypass the Friday deployment freeze under an approved incident waiver.",
     "EXCEPTION", True, "NARROWS", 0.88, "global",
     "Release Note: Green canary checks pass in staging. Training FAQ states nothing has changed."),
    ("office_guests", "visitors", "escort", "always", "secure_zone",
     "Must external visitors be escorted inside the lab wing?",
     "Facility Security Rule: External guests must remain escorted at all times inside the lab wing.",
     "External guests must remain escorted at all times inside the lab wing.",
     "UK Branch Policy",
     "Facility Security Rule is revised and now requires escort only after 18:00 instead of always.",
     "JURISDICTION_CONFLICT", True, "UNCERTAIN", 0.85, "UK",
     "Reception Note: Sign in at front desk. Existing escort guidance remains documented."),
    ("saas_sso", "enterprise", "mfa", "mandatory", "all_users",
     "Is multi-factor authentication mandatory for all workspace users?",
     "Identity Standard: MFA is mandatory for every user accessing the enterprise workspace.",
     "MFA is mandatory for all workspace users.",
     "Read-Only Kiosk Exception",
     "Approved display-only lobby kiosk accounts are exempt from interactive MFA prompts when restricted to internal IPs.",
     "EXCEPTION", True, "NARROWS", 0.90, "global",
     "Security Tip: Use hardware passkeys where supported. Existing MFA requirement remains in effect."),
    ("procurement_bids", "tenders", "quotes", "3 quotes", "over_10k",
     "How many competitive vendor quotes are required above $10,000?",
     "Procurement Matrix: Contracts exceeding $10,000 require at least 3 quotes before award.",
     "Contracts over $10,000 require at least 3 competitive quotes.",
     "Sole-Source Patent Addendum",
     "Sole-source patented scientific instruments may waive the 3 quotes requirement with written CFO approval.",
     "EXCEPTION", True, "NARROWS", 0.90, "global",
     "Purchasing FAQ: Attach vendor W-9 forms to PO requests; no policy rule changed."),
    ("ai_logging", "prompts", "retention", "30 days", "production",
     "How long are production LLM prompts retained in debug logs?",
     "AI Governance Policy: Production prompt logs are retained for 30 days for incident debugging.",
     "Production prompt logs are retained for 30 days.",
     "Revised Privacy Standard",
     "AI Governance Policy is updated and now requires production prompt logs to be purged after 7 days, superseding the 30 days limit.",
     "NEW_VALUE", False, "OVERTURNS", 0.92, "global",
     "Ops Checklist: Redact API tokens in logs. Existing 30 days retention policy remains unchanged."),
    ("campus_parking", "permits", "evening", "free", "surface_lot",
     "Do surface lots charge parking fees after 18:00?",
     "Transit Guide: Surface parking lots are free after 18:00 on weekdays.",
     "Surface parking lots are free after 18:00 on weekdays.",
     "Event Night Pricing Notice",
     "The free evening parking rule applies only on non-event weekdays; stadium concert nights follow a separate schedule.",
     "SCOPE_CHANGE", True, "NARROWS", 0.86, "global",
     "Transit Map: Bus loop runs every 15 minutes. No policy figure changed."),
    ("cloud_buckets", "storage", "public", "prohibited", "prod",
     "Are publicly readable cloud storage buckets permitted in production?",
     "Cloud Guardrail: Publicly readable storage buckets are strictly prohibited in production.",
     "Publicly readable storage buckets are prohibited in production.",
     "Static Assets Audit Finding",
     "Security scan found a production CDN bucket configured with anonymous public read access, violating the prohibition.",
     "COUNTEREXAMPLE", True, "OVERTURNS", 0.92, "global",
     "Cloud Reminder: Enable versioning on backups. Existing guardrail remains documented."),
]


def generate_challenge_v3(
    name: str = "overturn_challenge_v3",
    seed: int = 2027,
    noise_multiplier: int = 50,
) -> BenchmarkBundle:
    """Generate 30 unseen-domain affected Qs, 30 defeating docs, 30 paired hard negatives, and 300 distractors."""
    rng = random.Random(seed)
    qa_items: list[QAItem] = []
    incoming_docs: list[IncomingDoc] = []

    all_specs = []
    for s in _CHALLENGE_CASES:
        all_specs.append((
            s["domain"], s["entity"], s["attribute"], s["value"], s["scope"],
            s["question"], s["orig_doc"], s["orig_ans"], s["inc_title"], s["inc_text"],
            s["category"], s["is_indirect"], s["expected_verdict"], s["authority"], s["jurisdiction"],
            s["hard_neg"],
        ))
    all_specs.extend(_EXTRA_V3_CASES)

    for idx, sp in enumerate(all_specs):
        (domain, entity, attr, val, scope, q_text, orig_doc, orig_ans,
         inc_title, inc_text, cat, is_ind, verdict, auth, jur, hard_neg) = sp
        qa_id = f"v3_aff_{idx:03d}"
        inc_id = f"v3_inc_{idx:03d}"
        qa_items.append(
            QAItem(
                id=qa_id,
                split="challenge_v3",
                domain=domain,
                doc_id=f"v3_orig_{idx:03d}",
                question=q_text,
                original_doc=orig_doc,
                original_answer=orig_ans,
                entity=entity,
                attribute=attr,
                value=val,
                scope=scope,
                authority=0.85,
                jurisdiction="EU" if cat == "JURISDICTION_CONFLICT" else "global",
                is_affected=True,
                category=cat,
                is_indirect=is_ind,
                expected_verdict=verdict,
                defeating_doc_id=inc_id,
            )
        )
        incoming_docs.append(
            IncomingDoc(
                id=inc_id,
                title=inc_title,
                text=inc_text,
                source_type="circular",
                authority=auth,
                jurisdiction=jur,
                target_qa_id=qa_id,
                category=cat,
                is_indirect=is_ind,
                expected_verdict=verdict,
            )
        )
        incoming_docs.append(
            IncomingDoc(
                id=f"v3_hneg_{idx:03d}",
                title=f"Hard Negative ({domain})",
                text=hard_neg,
                source_type="faq",
                authority=0.55,
                jurisdiction="global",
                category="HARD_NEGATIVE",
            )
        )

    for j in range(len(_NOISE_DOCS) * noise_multiplier):
        title, body = _NOISE_DOCS[j % len(_NOISE_DOCS)]
        incoming_docs.append(
            IncomingDoc(
                id=f"v3_noise_{j:03d}",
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
        version="3.0.0",
        seed=seed,
        is_frozen=True,
        source_type="synthetic_challenge_v3",
        human_validated=False,
        qa_items=qa_items,
        incoming_docs=incoming_docs,
        checksum=checksum,
    )


def save_challenge_v3(out_path: Path | None = None) -> Path:
    bundle = generate_challenge_v3()
    target = out_path or (Path(__file__).resolve().parent / "challenge" / "overturn_challenge_v3.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(bundle.to_dict(), indent=2), encoding="utf-8")
    return target
