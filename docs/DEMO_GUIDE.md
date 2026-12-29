# Overturn — Demonstration Guide

Run `.\scripts\demo.ps1` (or click **Load Synthetic Demo Scenario** in the web console).

## What the Reproducible Synthetic Demo Executes
1. **Ingests two illustrative policy documents** (explicitly labeled `[DEMO]` / synthetic):
   - Academic Attendance Policy: *"Students must maintain 75% attendance to appear in examinations."*
   - Contractor Notice Policy: *"Standard contractor engagements require 30 days written notice prior to termination."*
2. **Creates two watched historical answers**, extracts 3 atomic claims, and compiles 15 typed defeaters across all 5 categories (`NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`).
3. **Ingests three new incoming documents** (without editing the originals!):
   - *Medical Exemption Circular* (`65% attendance` for approved medical exemptions) -> **2 `NARROWS` alerts** with proposed revised answers.
   - *Grant-Funded Contractor Circular* (`7 days' notice` for grant-funded contracts) -> **1 `NARROWS` alert** with proposed revised answer.
   - *Cafeteria Menu Update* (unrelated) -> **0 candidates retrieved, 0 verifier calls, 0 alerts**.

Operating mode is printed honestly (`lightweight_demo`, `is_real_ai=False`).
