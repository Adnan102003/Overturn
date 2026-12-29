# Overturn — Reproducible 5-Minute Live Demonstration Script

**Goal:** Show how Overturn detects **indirect knowledge invalidation** when a new policy circular modifies an existing answer—without manual re-querying, without overwriting history, and on an **8 GB RAM CPU-only laptop**.

- **Operating Mode:** `lightweight_demo` (deterministic CPU adapters; optional `compact_neural` INT8 ONNX also supported)
- **Prerequisite:** Server running at `http://127.0.0.1:8000/` (`.\scripts\start.ps1`)
- **CLI Alternative:** Run `.\.venv\Scripts\python.exe -m scripts.seed_demo` to execute the exact same synthetic scenario from the terminal.

---

## Minute 0:00 – 0:45 | Frame the Problem & Launch Console

1. Open **http://127.0.0.1:8000/** in your browser.
2. Sign in or click **Create Account** to register a local user (automatically creates a private workspace with `workspace_manager` role).
3. **Talking point:**
   > *"Standard RAG answers a question once and forgets it. If a registrar issues a medical exemption circular tomorrow, every past answer saying '75% attendance required' is silently wrong. Overturn turns incoming documents into queries against a typed Defeater Index."*
4. Point out the topbar pills: **`lightweight_demo`** (honest mode badge) and **live OS RSS (`~75–100 MB`)**.

## Minute 0:45 – 1:45 | Run the End-to-End Synthetic Demo

1. On the **Overview Dashboard**, click **Load Synthetic Demo Scenario**.
2. Overturn executes the complete workflow in `< 0.5 seconds`:
   - Ingests two baseline policies: *Academic Attendance Policy (`75%`)* and *Contractor Notice Policy (`30 days`)*.
   - Generates two cited answers, extracts `3` atomic factual claims, and compiles `15` typed defeaters (`3` per category).
   - Ingests **three incoming documents**:
     1. *Medical Exemption Circular* (`65%` medical exemption) → **`NARROWS`** alert!
     2. *Grant-Funded Contractor Circular* (`7 days'` notice) → **`NARROWS`** alert!
     3. *Cafeteria Menu Update* (unrelated pumpkin soup) → **`0` false alarms!**
3. **Talking point:** *"Notice the unrelated bulletin produced zero alerts, and because we enforce domain-specific grounding, the medical circular does NOT falsely trigger on the contractor notice answer."*

## Minute 1:45 – 2:45 | Inspect Defeater Index & Evidence Diff

1. Click **Defeater Explorer** in the sidebar.
   - Show the five typed categories: `NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`.
   - Highlight the transparency banner: defeaters are *hypothetical conditions of defeat*, stored strictly separate from verified documents.
2. Click **Alert Inbox** (`3 unread / 3 total`).
   - Show the side-by-side **OLD CLAIM** vs **NEW EVIDENCE** comparison and the wrapped **Proposed Revision**.
   - Filter alerts by searching `Medical` or selecting verdict `NARROWS`.

## Minute 2:45 – 3:45 | Apply Revision & Verify Immutable History

1. On the *Grant-Funded Contractor Circular* alert, click **Apply Revision**.
   - Overturn creates **v2** and approves it (as `workspace_manager`), resolving the alert.
2. Click **Watched Answers**, then click **Inspect** on the contractor notice answer.
   - Show **Answer Versions (2)**: **`v2 (approved)`** is now active while **`v1 (approved)`** remains permanently preserved.
3. Click **Knowledge Base**, search `Attendance`, and click **Preview** to show extracted text, active chunk metadata, and **Versions** / **Permissions** modals.

## Minute 3:45 – 4:30 | Research Benchmarks & Honest Disclosure

1. Click **Benchmarks & Ablations**.
   - Show the dataset visibility badge (`workspace`), license (`MIT`), and frozen status.
   - Optionally click **Run Smoke Benchmark (80 Q)** to execute all 8 baselines live (~12s) and highlight **`overturn_defeater_index`** vs `bm25_lexical` and `full_reevaluation`.
2. **Talking point:** *"On the harder Challenge V3 benchmark, our Defeater Index cuts verifier calls by 69% versus BM25 (`2.03%` vs `6.51%`), and our optional INT8 ONNX model hits `90%` recall at `402 MB` peak RAM. We honestly report that precision (`44%` det / `37.5%` neural) still needs domain fine-tuning to beat `60%`."*

## Minute 4:30 – 5:00 | Security, Transparency & Close

1. Open **Settings**.
   - Show the **3-way Inference Capabilities** badges: `Deterministic Verification: Active`, `Neural Semantic (ONNX): Not Loaded` (or `Active` in `compact_neural`), and `Generative LLM: Not Loaded`.
   - Point out live OS Process RSS, Peak Working Set, and Host Free RAM.
2. Mention security highlights: confidential docs never leak into unauthorized alerts/answers/RAG, HS256 JWT + refresh rotation revoked on **Sign Out**, and Research API RBAC prevents viewers from running heavy benchmarks.
3. **Close:** *"Everything runs locally on a laptop with zero paid APIs, 40 passing tests, and 20/20 real Chrome E2E checks. Interactive OpenAPI docs are at `/docs`."*
