"""Idempotent versioned document ingestion pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.adapters.base import EmbeddingAdapter
from packages.core.adapters.deterministic import tokenize
from packages.core.enums import DocumentStatus
from packages.core.models import (
    ChunkEmbedding,
    Document,
    DocumentChunk,
    DocumentVersion,
)
from packages.ingestion.chunker import chunk_text
from packages.ingestion.parsers import normalize_text, parse_document_bytes
from packages.retrieval.fts5 import index_chunk_fts
from packages.security.sanitize import detect_prompt_injection_signals, sha256_text


@dataclass
class IngestionResult:
    document: Document
    version: DocumentVersion
    chunks: list[DocumentChunk]
    duplicate_chunks: int
    is_duplicate_document: bool
    warnings: list[str] = field(default_factory=list)
    injection_signals: list[str] = field(default_factory=list)


def ingest_document_content(
    db: Session,
    workspace_id: str,
    title: str,
    filename: str,
    raw_bytes: bytes,
    embedding_adapter: EmbeddingAdapter,
    collection_id: str | None = None,
    uploaded_by: str | None = None,
    source_authority: float = 0.7,
    source_type: str = "policy",
    jurisdiction: str | None = None,
    published_at: datetime | None = None,
    effective_at: datetime | None = None,
    access_level: str = "workspace",
    metadata: dict[str, Any] | None = None,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
    existing_document: Document | None = None,
    change_summary: str = "Initial upload",
    is_synthetic: bool = False,
) -> IngestionResult:
    parsed = parse_document_bytes(filename, raw_bytes)
    text = normalize_text(parsed.text)
    doc_hash = sha256_text(text)
    injection_signals = detect_prompt_injection_signals(text)

    # Check exact duplicate inside workspace when creating a new doc
    is_dup_doc = False
    if existing_document is None:
        dup = db.execute(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.content_hash == doc_hash,
                Document.is_archived.is_(False),
            )
        ).scalars().first()
        if dup is not None:
            is_dup_doc = True

    combined_meta = dict(parsed.metadata or {})
    combined_meta.update(metadata or {})
    if parsed.warnings:
        combined_meta["warnings"] = parsed.warnings
    if injection_signals:
        combined_meta["prompt_injection_flags"] = injection_signals

    if existing_document is None:
        doc = Document(
            workspace_id=workspace_id,
            collection_id=collection_id,
            title=title.strip() or filename,
            filename=filename,
            mime_type=parsed.mime_type,
            file_extension=("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ".txt",
            file_size_bytes=len(raw_bytes),
            content_hash=doc_hash,
            status=DocumentStatus.PROCESSING.value,
            current_version=1,
            source_authority=max(0.0, min(1.0, float(source_authority))),
            source_type=source_type,
            jurisdiction=jurisdiction,
            published_at=published_at,
            effective_at=effective_at,
            access_level=access_level,
            metadata_json=combined_meta,
            is_synthetic=is_synthetic,
            uploaded_by=uploaded_by,
        )
        db.add(doc)
        db.flush()
        version_number = 1
    else:
        doc = existing_document
        # Deactivate prior version's chunks (preserve them for audit/history!)
        old_chunks = db.execute(
            select(DocumentChunk).where(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.is_active.is_(True),
            )
        ).scalars().all()
        for oc in old_chunks:
            oc.is_active = False

        version_number = doc.current_version + 1
        doc.current_version = version_number
        doc.content_hash = doc_hash
        doc.file_size_bytes = len(raw_bytes)
        doc.mime_type = parsed.mime_type
        doc.status = DocumentStatus.PROCESSING.value
        doc.source_authority = max(0.0, min(1.0, float(source_authority)))
        if jurisdiction is not None:
            doc.jurisdiction = jurisdiction
        if effective_at is not None:
            doc.effective_at = effective_at
        if published_at is not None:
            doc.published_at = published_at
        doc.metadata_json = {**(doc.metadata_json or {}), **combined_meta}
        db.flush()

    doc_version = DocumentVersion(
        document_id=doc.id,
        workspace_id=workspace_id,
        version_number=version_number,
        content_hash=doc_hash,
        extracted_text=text,
        char_count=len(text),
        change_summary=change_summary,
        metadata_json=combined_meta,
        created_by=uploaded_by,
    )
    db.add(doc_version)
    db.flush()

    text_chunks = chunk_text(text, chunk_size=chunk_size, overlap=chunk_overlap)
    existing_hashes = set(
        db.execute(
            select(DocumentChunk.content_hash).where(
                DocumentChunk.workspace_id == workspace_id,
                DocumentChunk.is_active.is_(True),
            )
        ).scalars().all()
    )

    created_chunks: list[DocumentChunk] = []
    dup_count = 0
    for tc in text_chunks:
        is_dup = tc.content_hash in existing_hashes
        if is_dup:
            dup_count += 1
        else:
            existing_hashes.add(tc.content_hash)
        dc = DocumentChunk(
            workspace_id=workspace_id,
            document_id=doc.id,
            document_version_id=doc_version.id,
            version_number=version_number,
            chunk_index=tc.index,
            text=tc.text,
            normalized_text=tc.normalized_text,
            content_hash=tc.content_hash,
            char_start=tc.char_start,
            char_end=tc.char_end,
            tokens_json=tokenize(tc.text),
            is_duplicate=is_dup,
            is_active=True,
            metadata_json={"injection_flags": detect_prompt_injection_signals(tc.text)},
        )
        db.add(dc)
        created_chunks.append(dc)
    db.flush()

    # Keep SQLite FTS5 BM25 index synchronized
    for c in created_chunks:
        index_chunk_fts(db, c.id, workspace_id, doc.id, c.text)

    # Batch embeddings
    if created_chunks:
        vectors = embedding_adapter.embed([c.text for c in created_chunks])
        model_name = embedding_adapter.metadata.model_name
        for c, vec in zip(created_chunks, vectors):
            db.add(
                ChunkEmbedding(
                    workspace_id=workspace_id,
                    chunk_id=c.id,
                    model_name=model_name,
                    dimension=len(vec),
                    vector_json=vec,
                )
            )

    doc_version.chunk_count = len(created_chunks)
    doc.status = DocumentStatus.INDEXED.value
    doc.error_message = None
    db.flush()

    return IngestionResult(
        document=doc,
        version=doc_version,
        chunks=created_chunks,
        duplicate_chunks=dup_count,
        is_duplicate_document=is_dup_doc,
        warnings=parsed.warnings,
        injection_signals=injection_signals,
    )
