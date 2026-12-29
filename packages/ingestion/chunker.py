"""Configurable sentence-aware text chunker with overlap, offsets, and hashing."""

from __future__ import annotations

import re
from dataclasses import dataclass

from packages.security.sanitize import sha256_text

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


@dataclass
class TextChunk:
    index: int
    text: str
    normalized_text: str
    char_start: int
    char_end: int
    content_hash: str


def split_sentences(text: str) -> list[tuple[str, int, int]]:
    results: list[tuple[str, int, int]] = []
    pos = 0
    for m in _SENTENCE_SPLIT_RE.finditer(text):
        seg = text[pos : m.start()].strip()
        if seg:
            actual_start = text.find(seg, pos, m.start() + 1)
            results.append((seg, actual_start, actual_start + len(seg)))
        pos = m.end()
    tail = text[pos:].strip()
    if tail:
        actual_start = text.find(tail, pos)
        results.append((tail, actual_start, actual_start + len(tail)))
    return results


def chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> list[TextChunk]:
    clean = (text or "").strip()
    if not clean:
        return []
    chunk_size = max(120, chunk_size)
    overlap = max(0, min(overlap, chunk_size // 2))

    if len(clean) <= chunk_size:
        norm = re.sub(r"\s+", " ", clean.lower()).strip()
        return [
            TextChunk(
                index=0,
                text=clean,
                normalized_text=norm,
                char_start=0,
                char_end=len(clean),
                content_hash=sha256_text(norm),
            )
        ]

    chunks: list[TextChunk] = []
    start = 0
    idx = 0
    total = len(clean)
    while start < total:
        end = min(total, start + chunk_size)
        if end < total:
            # Prefer snapping to sentence or newline boundary
            boundary = max(
                clean.rfind(". ", start + chunk_size // 2, end),
                clean.rfind("\n", start + chunk_size // 2, end),
                clean.rfind(" ", start + chunk_size // 2, end),
            )
            if boundary > start:
                end = boundary + 1
        piece = clean[start:end].strip()
        if piece:
            norm = re.sub(r"\s+", " ", piece.lower()).strip()
            chunks.append(
                TextChunk(
                    index=idx,
                    text=piece,
                    normalized_text=norm,
                    char_start=start,
                    char_end=end,
                    content_hash=sha256_text(norm),
                )
            )
            idx += 1
        if end >= total:
            break
        start = max(start + 1, end - overlap)
    return chunks
