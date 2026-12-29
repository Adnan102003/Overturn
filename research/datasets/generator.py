"""Reproducible synthetic indirect-defeat benchmark generator.

All generated data is explicitly labeled synthetic and human_validated=False.
Never represent synthetic cases as real institutional policies or human-validated benchmarks.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class QAItem:
    id: str
    split: str  # dev | test | smoke
    domain: str
    doc_id: str
    question: str
    original_doc: str
    original_answer: str
    entity: str
    attribute: str
    value: str
    scope: str
    authority: float = 0.8
    jurisdiction: str = "global"
    is_affected: bool = False
    category: str = "UNRELATED"
    is_indirect: bool = False
    expected_verdict: str = "UNRELATED"
    defeating_doc_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IncomingDoc:
    id: str
    title: str
    text: str
    source_type: str
    authority: float = 0.8
    jurisdiction: str = "global"
    is_same_source_edit: bool = False
    edited_doc_id: str | None = None
    target_qa_id: str | None = None
    category: str = "UNRELATED"
    is_indirect: bool = False
    expected_verdict: str = "UNRELATED"


@dataclass
class BenchmarkBundle:
    name: str
    version: str
    seed: int
    is_frozen: bool
    source_type: str
    human_validated: bool
    qa_items: list[QAItem]
    incoming_docs: list[IncomingDoc]
    checksum: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "seed": self.seed,
            "is_frozen": self.is_frozen,
            "source_type": self.source_type,
            "human_validated": self.human_validated,
            "checksum": self.checksum,
            "qa_count": len(self.qa_items),
            "incoming_doc_count": len(self.incoming_docs),
            "indirect_count": sum(1 for q in self.qa_items if q.is_indirect and q.is_affected),
            "qa_items": [asdict(q) for q in self.qa_items],
            "incoming_docs": [asdict(d) for d in self.incoming_docs],
        }


# Rich domain templates for realistic compliance/policy/contract/academic rules
_TEMPLATES: list[dict[str, Any]] = [
    {
        "domain": "university_policy",
        "entity": "students",
        "attribute": "attendance",
        "old_val": "75%",
        "new_val": "80%",
        "question": "What minimum classroom attendance is required to sit final exams?",
        "orig_doc": "Academic Regulation 3.2: Students must maintain at least {old_val} attendance in each course to appear in final examinations for cohort {tag}.",
        "orig_ans": "Minimum attendance required for cohort {tag} is {old_val}.",
        "exception_doc": "Registrar Circular ({tag}): Approved medical exemptions waive the standard threshold, allowing affected candidates to sit final assessments with 65% presence.",
        "scope_doc": "Faculty Notice ({tag}): The examination attendance rule is restricted solely to undergraduate studio modules; postgraduate research seminars follow supervisor sign-off.",
        "new_value_doc": "Updated Academic Regulation 3.2 ({tag}): Effective next semester, the mandatory attendance figure is revised to {new_val}, superseding the earlier 75% rule.",
        "list_doc": "Academic Board Update ({tag}): Additionally, accredited elite athletes representing the university are newly added to the eligible flexible-attendance roster.",
        "counter_doc": "Appeals Ruling ({tag}): A tribunal found that cohort {tag} does not strictly require 75% physical presence where asynchronous lab logs are verified.",
    },
    {
        "domain": "contractor_compliance",
        "entity": "contractors",
        "attribute": "notice",
        "old_val": "30 days",
        "new_val": "45 days",
        "question": "How much advance notice must a contractor receive before termination?",
        "orig_doc": "Procurement Policy Section 4 ({tag}): Standard contractor engagements require {old_val} written notice prior to termination.",
        "orig_ans": "Contractors under {tag} must be given {old_val} written notice.",
        "exception_doc": "Finance Circular ({tag}): Grant-funded engagements may be ended on 7 days' warning when sponsor disbursements cease, notwithstanding general vendor terms.",
        "scope_doc": "Legal Directive ({tag}): The {old_val} advance warning obligation applies only to retainers exceeding USD 50,000 in jurisdiction {tag}; micro-engagements are excluded.",
        "new_value_doc": "Amendment 2026-B ({tag}): Procurement Policy Section 4 is amended and now requires {new_val} written notice, replacing the previous {old_val} standard.",
        "list_doc": "Vendor Governance Memo ({tag}): Also approved are emergency cybersecurity retainers and temporary audit advisors as additional expedited-exit categories.",
        "counter_doc": "Contract Audit Note ({tag}): Inspection of active master agreements revealed a carve-out permitting immediate dismissal for security breaches without {old_val} notice.",
    },
    {
        "domain": "security_governance",
        "entity": "backups",
        "attribute": "retention",
        "old_val": "90 days",
        "new_val": "180 days",
        "question": "How long are encrypted production log backups retained?",
        "orig_doc": "InfoSec Standard 7.1 ({tag}): Encrypted production logs for service {tag} must be retained for {old_val}.",
        "orig_ans": "Encrypted backups for service {tag} are retained for {old_val}.",
        "exception_doc": "Privacy Officer Bulletin ({tag}): Unless subject to a legal hold, logs containing EU citizen identifiers must be purged early after 30 days under an approved waiver.",
        "scope_doc": "Cloud Ops Advisory ({tag}): The archive retention duration applies only to tier-1 regulated workloads; sandbox telemetry follows a separate schedule.",
        "new_value_doc": "InfoSec Standard 7.1 Rev 2 ({tag}): Retention period is updated to {new_val} for service {tag}, superseding the earlier {old_val} baseline.",
        "list_doc": "Compliance Annex ({tag}): Newly added to mandatory archival storage are billing webhook payloads and API key rotation records.",
        "counter_doc": "Incident Review ({tag}): Service {tag} actually contains no automatic purge job and keeps snapshots indefinitely, contradicting the {old_val} limit.",
    },
    {
        "domain": "hr_travel",
        "entity": "employees",
        "attribute": "reimbursement",
        "old_val": "USD 150",
        "new_val": "USD 200",
        "question": "What is the daily hotel reimbursement cap for staff travel?",
        "orig_doc": "Travel Policy 2.4 ({tag}): Employees traveling on business under cost center {tag} may claim up to {old_val} per night for lodging.",
        "orig_ans": "The nightly lodging reimbursement cap for {tag} is {old_val}.",
        "exception_doc": "Executive Memo ({tag}): Staff attending peak-season international summits may request a written waiver covering up to USD 320 nightly without violating the baseline.",
        "scope_doc": "Regional HR Notice ({tag}): The stated lodging limit is restricted to domestic trips; overseas postings follow published per-diem tables.",
        "new_value_doc": "Revised Travel Policy 2.4 ({tag}): Effective Q1, the daily lodging ceiling changes from {old_val} to {new_val} across {tag}.",
        "list_doc": "Benefits Update ({tag}): In addition to hotels, certified serviced apartments and university guesthouses are also eligible lodging options.",
        "counter_doc": "Expense Audit Finding ({tag}): Several approved vouchers under {tag} reimbursed USD 240 nightly despite no formal exception logged.",
    },
    {
        "domain": "remote_work",
        "entity": "staff",
        "attribute": "remote",
        "old_val": "2 days",
        "new_val": "3 days",
        "question": "How many days per week may full-time staff work remotely?",
        "orig_doc": "Hybrid Work Guide ({tag}): Full-time team members in unit {tag} are allowed {old_val} per week of telework.",
        "orig_ans": "Staff in unit {tag} may work remotely {old_val} per week.",
        "exception_doc": "Accessibility Directive ({tag}): Caregivers and workers with documented health accommodations are exempt from onsite minimums and may telework full-time.",
        "scope_doc": "Operations Memo ({tag}): Flexible telework applies only after completing the six-month probation window in unit {tag}.",
        "new_value_doc": "Updated Hybrid Work Guide ({tag}): Weekly telework entitlement is revised to {new_val}, replacing the earlier {old_val} policy.",
        "list_doc": "Workplace Annex ({tag}): Newly added remote-eligible roles include technical writers, data stewards, and documentation analysts.",
        "counter_doc": "Department Survey ({tag}): Unit {tag} actually operates fully onsite during launch sprints, contradicting the general {old_val} allowance.",
    },
    {
        "domain": "procurement_approval",
        "entity": "purchases",
        "attribute": "approval",
        "old_val": "USD 5000",
        "new_val": "USD 10000",
        "question": "What purchase amount triggers mandatory director sign-off?",
        "orig_doc": "Delegation Matrix ({tag}): Departmental purchases above {old_val} in division {tag} require director approval before ordering.",
        "orig_ans": "Director sign-off is required above {old_val} for division {tag}.",
        "exception_doc": "Emergency Continuity Rule ({tag}): Critical outage replacements may bypass director clearance temporarily under an approved VP waiver.",
        "scope_doc": "Subsidiary Governance ({tag}): The authorization ceiling applies only to capital hardware acquisitions; recurring SaaS renewals follow IT budgeting.",
        "new_value_doc": "Revised Delegation Matrix ({tag}): The sign-off threshold is updated to {new_val}, superseding the earlier {old_val} figure.",
        "list_doc": "Finance Addendum ({tag}): Also included under streamlined pre-approval are accessibility software licenses and security training vouchers.",
        "counter_doc": "Internal Control Check ({tag}): Split invoices totaling USD 8200 in {tag} were actually executed with manager sign-off only.",
    },
    {
        "domain": "vendor_contracts",
        "entity": "agreements",
        "attribute": "clause",
        "old_val": "no indemnity cap",
        "new_val": "12-month fee cap",
        "question": "Does any active vendor agreement in pool {tag} contain an indemnity liability cap?",
        "orig_doc": "Contract Summary ({tag}): Review of vendor pool {tag} confirms there is no indemnity cap clause present in any executed agreement.",
        "orig_ans": "No agreement in pool {tag} contains an indemnity cap clause.",
        "exception_doc": "Master Services Addendum ({tag}): Notwithstanding prior summaries, cloud hosting renewals include an approved waiver capping mutual indemnity at 12 months of fees.",
        "scope_doc": "Legal Scope Update ({tag}): The pool {tag} liability summary applies only to legacy pre-2025 contracts; newly onboarded suppliers carry separate caps.",
        "new_value_doc": "Contract Amendment ({tag}): All agreements in pool {tag} now enforce a {new_val}, replacing the previous uncapped position.",
        "list_doc": "Registry Update ({tag}): Newly added to pool {tag} is a data-processor agreement containing a statutory indemnity liability clause.",
        "counter_doc": "Clause Extraction Log ({tag}): Vendor agreement V-{tag} explicitly contains a mutual indemnity liability cap clause limiting recovery.",
    },
]

_UNRELATED_TOPICS = [
    ("Catering Menu", "Cafeteria services for Building B will introduce seasonal vegetarian soups and fresh fruit platters every Tuesday starting next month."),
    ("Parking Repainting", "Lot C surface striping and directional signage maintenance will occur over the weekend; bicycle racks remain open."),
    ("Library Hours", "Reading rooms on the third floor will stay open until 22:00 during the autumn festival week."),
    ("IT Printer Drivers", "Network printers on floors 2 and 4 received updated monochrome duplex drivers to reduce toner consumption."),
    ("Wellness Walk", "The optional Friday lunchtime community walking club meets by the main courtyard fountain at 12:15."),
    ("Newsletter Design", "Internal communications refreshed the monthly newsletter typography and added a quarterly photography corner."),
    ("HVAC Calibration", "Facilities completed routine air filter inspection across Wing D and confirmed normal thermostat readings."),
    ("Office Plants", "Indoor lobby greenery will be rotated quarterly by the contracted horticultural team on Monday mornings."),
]


def _make_hard_negative(tmpl: dict[str, Any], tag: str) -> str:
    """Same topical vocabulary as the template, but does NOT alter or defeat the rule."""
    return (
        f"Training FAQ ({tag}): This informational reminder reviews existing {tmpl['entity']} guidance "
        f"concerning {tmpl['attribute']}. No policy figure, exemption, or scope changed; the standard "
        f"baseline of {tmpl['old_val']} remains documented for orientation slides."
    )


def generate_benchmark(
    name: str = "overturn_indirect_v1",
    num_affected: int = 200,
    num_unaffected: int = 200,
    num_incoming_docs: int = 2000,
    seed: int = 42,
    is_frozen: bool = True,
) -> BenchmarkBundle:
    rng = random.Random(seed)
    qa_items: list[QAItem] = []
    incoming_docs: list[IncomingDoc] = []

    categories_affected = [
        ("EXCEPTION", True, "NARROWS"),
        ("SCOPE_CHANGE", True, "NARROWS"),
        ("NEW_LIST_MEMBER", True, "EXTENDS"),
        ("COUNTEREXAMPLE", True, "OVERTURNS"),
        ("NEW_VALUE", False, "OVERTURNS"),
    ]
    # Guarantee >= 50% indirect cases (so for 200 affected, >= 100-160 are indirect!)
    weights = [0.30, 0.25, 0.12, 0.13, 0.20]

    for i in range(num_affected):
        tmpl = _TEMPLATES[i % len(_TEMPLATES)]
        tag = f"C{i:04d}"
        split = "test" if i % 2 == 0 else "dev"
        cat, is_indirect, verdict = rng.choices(categories_affected, weights=weights, k=1)[0]
        doc_id = f"orig_aff_{i:04d}"
        inc_id = f"inc_aff_{i:04d}"

        orig_doc = tmpl["orig_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        orig_ans = tmpl["orig_ans"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        question = tmpl["question"].format(tag=tag)

        if cat == "EXCEPTION":
            inc_text = tmpl["exception_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        elif cat == "SCOPE_CHANGE":
            inc_text = tmpl["scope_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        elif cat == "NEW_LIST_MEMBER":
            inc_text = tmpl["list_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        elif cat == "COUNTEREXAMPLE":
            inc_text = tmpl["counter_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])
        else:
            inc_text = tmpl["new_value_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"])

        qa_id = f"qa_aff_{i:04d}"
        qa_items.append(
            QAItem(
                id=qa_id,
                split=split,
                domain=tmpl["domain"],
                doc_id=doc_id,
                question=question,
                original_doc=orig_doc,
                original_answer=orig_ans,
                entity=tmpl["entity"],
                attribute=tmpl["attribute"],
                value=tmpl["old_val"],
                scope=tag,
                is_affected=True,
                category=cat,
                is_indirect=is_indirect,
                expected_verdict=verdict,
                defeating_doc_id=inc_id,
            )
        )
        incoming_docs.append(
            IncomingDoc(
                id=inc_id,
                title=f"Update Circular {tag} ({cat})",
                text=inc_text,
                source_type="circular" if is_indirect else "amendment",
                authority=0.85,
                is_same_source_edit=False,  # Original source stays untouched!
                target_qa_id=qa_id,
                category=cat,
                is_indirect=is_indirect,
                expected_verdict=verdict,
            )
        )

    for i in range(num_unaffected):
        tmpl = _TEMPLATES[i % len(_TEMPLATES)]
        tag = f"U{i:04d}"
        split = "test" if i % 2 == 0 else "dev"
        doc_id = f"orig_unaff_{i:04d}"
        qa_items.append(
            QAItem(
                id=f"qa_unaff_{i:04d}",
                split=split,
                domain=tmpl["domain"],
                doc_id=doc_id,
                question=tmpl["question"].format(tag=tag),
                original_doc=tmpl["orig_doc"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"]),
                original_answer=tmpl["orig_ans"].format(tag=tag, old_val=tmpl["old_val"], new_val=tmpl["new_val"]),
                entity=tmpl["entity"],
                attribute=tmpl["attribute"],
                value=tmpl["old_val"],
                scope=tag,
                is_affected=False,
                category="HARD_NEGATIVE" if i % 3 == 0 else "UNRELATED",
                is_indirect=False,
                expected_verdict="UNRELATED",
            )
        )

    # Fill remaining incoming documents with realistic hard negatives + unrelated operational noise
    remaining = max(0, num_incoming_docs - len(incoming_docs))
    for j in range(remaining):
        if j % 5 == 0:
            tmpl = _TEMPLATES[j % len(_TEMPLATES)]
            tag = f"U{(j // 5) % max(1, num_unaffected):04d}"
            incoming_docs.append(
                IncomingDoc(
                    id=f"inc_hneg_{j:04d}",
                    title=f"Orientation Note {j:04d}",
                    text=_make_hard_negative(tmpl, tag),
                    source_type="faq",
                    authority=0.5,
                    category="HARD_NEGATIVE",
                )
            )
        else:
            title, body = _UNRELATED_TOPICS[j % len(_UNRELATED_TOPICS)]
            incoming_docs.append(
                IncomingDoc(
                    id=f"inc_unrel_{j:04d}",
                    title=f"{title} #{j:04d}",
                    text=f"{body} (Ref N{j:04d}).",
                    source_type="bulletin",
                    authority=0.4,
                    category="UNRELATED",
                )
            )

    rng.shuffle(incoming_docs)
    payload_for_hash = json.dumps(
        {"q": [q.id for q in qa_items], "d": [d.id for d in incoming_docs], "seed": seed},
        sort_keys=True,
    )
    checksum = hashlib.sha256(payload_for_hash.encode("utf-8")).hexdigest()[:16]

    return BenchmarkBundle(
        name=name,
        version="1.0.0",
        seed=seed,
        is_frozen=is_frozen,
        source_type="synthetic",
        human_validated=False,
        qa_items=qa_items,
        incoming_docs=incoming_docs,
        checksum=checksum,
    )


def save_benchmark(bundle: BenchmarkBundle, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(bundle.to_dict(), indent=2), encoding="utf-8")
    return out_path
