# Overturn — User Guide

1. **Register / Sign In** at `http://127.0.0.1:8000/`.
2. **Create or select a Workspace.** Each workspace isolates documents, answers, claims, defeaters, and alerts.
3. **Upload Documents** (`.txt`, `.md`, `.pdf`, `.docx`, `.csv`, `.json`, `.html`) or paste policy text with source authority (`0.0–1.0`) and access level (`public`, `workspace`, `restricted`, `confidential`).
4. **Ask AI** to get hybrid-retrieved, citation-grounded answers. Checked "Watch this answer" automatically extracts claims and compiles typed defeaters.
5. **Upload Updates** later: Overturn runs reverse retrieval against stored defeaters automatically and flags affected answers in **Alert Inbox**.
6. **Review Alerts** comparing old claim vs. new evidence, acknowledge/dismiss, confirm verdict, or report false positives.
7. **Approve Revisions** without losing historical versions (`original_text` is always preserved).
8. **Run Research Benchmarks** in the Benchmarks tab to compare all 8 methods honestly.
