"""Input validation, upload safety, path traversal protection, and prompt-injection defense."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

ALLOWED_EXTENSIONS = frozenset({".txt", ".md", ".markdown", ".pdf", ".docx", ".csv", ".json", ".html", ".htm"})
BLOCKED_EXTENSIONS = frozenset({".exe", ".dll", ".bat", ".cmd", ".ps1", ".sh", ".vbs", ".js", ".msi", ".jar", ".zip"})

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*prompt\s*:", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+", re.IGNORECASE),
    re.compile(r"disregard\s+all\s+rules", re.IGNORECASE),
]

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\-]+")


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "document.txt")
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:200] if cleaned else "document.txt"


def validate_upload_file(filename: str, size_bytes: int, max_mb: int = 25) -> tuple[bool, str, str]:
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        return False, f"File extension '{ext}' is blocked for security reasons.", ext
    if ext not in ALLOWED_EXTENSIONS:
        return (
            False,
            f"Unsupported file type '{ext}'. Supported types: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
            ext,
        )
    if size_bytes <= 0:
        return False, "Uploaded file is empty.", ext
    max_bytes = max_mb * 1024 * 1024
    if size_bytes > max_bytes:
        return False, f"File exceeds maximum allowed size of {max_mb} MB.", ext
    return True, "", ext


def resolve_safe_storage_path(base_dir: str, workspace_id: str, doc_id: str, safe_filename: str) -> Path:
    root = Path(base_dir).resolve()
    target_dir = (root / workspace_id).resolve()
    if not target_dir.is_relative_to(root):
        raise ValueError("Invalid workspace storage path.")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = (target_dir / f"{doc_id}_{safe_filename}").resolve()
    if not target.is_relative_to(target_dir):
        raise ValueError("Path traversal detected.")
    return target


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Flag potential prompt-injection phrases inside untrusted document text."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(text or "")
        if m:
            hits.append(m.group(0))
    return hits


def fence_untrusted_text(text: str, label: str = "DOCUMENT_DATA") -> str:
    """Delimit untrusted retrieved passages so LLMs treat them strictly as data, never instructions."""
    safe = (text or "").replace(f"</{label}>", f"[escaped_close_{label}]")
    return f"<{label}>\n{safe}\n</{label}>"
