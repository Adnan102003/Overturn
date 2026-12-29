"""Safe multi-format document text extraction (TXT, MD, CSV, JSON, HTML, PDF, DOCX)."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


@dataclass
class ParsedDocument:
    text: str
    mime_type: str
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = True
        elif tag.lower() in ("p", "br", "div", "li", "h1", "h2", "h3", "h4", "tr"):
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = False
        elif tag.lower() in ("p", "div", "li", "h1", "h2", "h3", "h4", "tr"):
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def normalize_text(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\x00", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_pdf(data: bytes) -> ParsedDocument:
    warnings: list[str] = []
    text_parts: list[str] = []
    page_count = 0
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)
        for idx, page in enumerate(reader.pages):
            extracted = page.extract_text() or ""
            if extracted.strip():
                text_parts.append(extracted)
            else:
                warnings.append(f"Page {idx + 1} yielded no extractable text (possibly scanned image; OCR not enabled).")
    except Exception as exc:
        warnings.append(f"PDF extraction warning: {exc}")
    text = normalize_text("\n\n".join(text_parts))
    if not text:
        warnings.append("PDF appears empty or scanned without embedded text layer.")
    return ParsedDocument(
        text=text,
        mime_type="application/pdf",
        metadata={"page_count": page_count},
        warnings=warnings,
    )


def _parse_docx(data: bytes) -> ParsedDocument:
    """Safe pure-stdlib DOCX paragraph extractor (no arbitrary macro execution)."""
    warnings: list[str] = []
    paragraphs: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise ValueError("Missing word/document.xml inside DOCX archive.")
            info = zf.getinfo("word/document.xml")
            max_xml_bytes = 20 * 1024 * 1024
            if info.file_size > max_xml_bytes:
                raise ValueError("DOCX XML exceeds safe extraction limit.")
            with zf.open(info, "r") as xml_fp:
                xml_bytes = xml_fp.read(max_xml_bytes + 1)
            if len(xml_bytes) > max_xml_bytes:
                raise ValueError("DOCX XML exceeds safe extraction limit.")
            root = ET.fromstring(xml_bytes)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            for p in root.findall(".//w:p", ns):
                runs = [t.text for t in p.findall(".//w:t", ns) if t.text]
                if runs:
                    paragraphs.append("".join(runs))
    except Exception as exc:
        warnings.append(f"DOCX extraction error: {exc}")
    return ParsedDocument(
        text=normalize_text("\n\n".join(paragraphs)),
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        metadata={"paragraph_count": len(paragraphs)},
        warnings=warnings,
    )


def _parse_csv(data: bytes) -> ParsedDocument:
    decoded = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(decoded))
    rows = list(reader)
    if not rows:
        return ParsedDocument(text="", mime_type="text/csv", metadata={"row_count": 0})
    headers = rows[0]
    lines: list[str] = []
    for row in rows[1:]:
        pairs = [f"{headers[i] if i < len(headers) else f'col_{i}'}: {val}" for i, val in enumerate(row)]
        lines.append("; ".join(pairs))
    return ParsedDocument(
        text=normalize_text("\n".join(lines)),
        mime_type="text/csv",
        metadata={"row_count": len(rows) - 1, "columns": headers},
    )


def _parse_json(data: bytes) -> ParsedDocument:
    decoded = data.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(decoded)
        if isinstance(parsed, dict):
            lines = [f"{k}: {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}" for k, v in parsed.items()]
            text = "\n".join(lines)
        elif isinstance(parsed, list):
            lines = [json.dumps(item, ensure_ascii=False) if isinstance(item, (dict, list)) else str(item) for item in parsed]
            text = "\n".join(lines)
        else:
            text = str(parsed)
    except json.JSONDecodeError:
        text = decoded
    return ParsedDocument(text=normalize_text(text), mime_type="application/json")


def _parse_html(data: bytes) -> ParsedDocument:
    decoded = data.decode("utf-8", errors="replace")
    parser = _TextHTMLParser()
    parser.feed(decoded)
    return ParsedDocument(text=normalize_text(parser.get_text()), mime_type="text/html")


def parse_document_bytes(filename: str, data: bytes) -> ParsedDocument:
    ext = Path(filename or "doc.txt").suffix.lower()
    if ext == ".pdf":
        return _parse_pdf(data)
    if ext == ".docx":
        return _parse_docx(data)
    if ext == ".csv":
        return _parse_csv(data)
    if ext == ".json":
        return _parse_json(data)
    if ext in (".html", ".htm"):
        return _parse_html(data)
    if ext in (".md", ".markdown"):
        return ParsedDocument(text=normalize_text(data.decode("utf-8", errors="replace")), mime_type="text/markdown")
    if ext == ".txt":
        return ParsedDocument(text=normalize_text(data.decode("utf-8", errors="replace")), mime_type="text/plain")
    raise ValueError(f"Unsupported file extension '{ext}'.")
