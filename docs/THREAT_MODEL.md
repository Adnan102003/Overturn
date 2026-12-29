# Overturn — Threat Model

| Threat | Vector | Mitigation | Residual Risk |
| --- | --- | --- | --- |
| Cross-workspace data leakage | Guessing `workspace_id` | Mandatory `require_workspace_access` membership check on all routes | Low |
| Alert-based info disclosure | Restricted doc triggers alert on public answer | `can_user_read_document` enforced at alert read & notification creation | Low |
| Prompt injection / retrieval poisoning | Malicious instructions in uploaded file | Untrusted-data fencing, delimiter escaping, signal flagging, alert rate limits | Medium (real LLMs) |
| Alert flooding DoS | Poisoned doc matching all answers | `max_alerts_per_doc` + dedup hash unique constraint + API rate limit | Low–Medium |
| Path traversal / malicious upload | `../../` or `.exe`/`.ps1` upload | Allowlist/blocklist + `resolve_safe_storage_path` + size cap | Low |
| Credential compromise | Brute-force / log leak | PBKDF2 210k iters, refresh rotation, password change revokes sessions, log redaction | Low |
| Silent history tampering | Overwriting past answers | Immutable `original_text` + versioned `answer_versions` + audit log | Low |
