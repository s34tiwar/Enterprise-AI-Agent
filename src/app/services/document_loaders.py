"""Load untrusted document bytes while preserving source structure."""

import io
import json
import re
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.models.document import ExtractedSection, LoadedDocument, SourceFormat
from app.services.document_errors import (
    DocumentTooLargeError,
    EmptyDocumentError,
    MalformedDocumentError,
    UnsupportedDocumentFormatError,
)

EXTENSION_FORMATS = {
    ".txt": SourceFormat.TXT,
    ".md": SourceFormat.MARKDOWN,
    ".markdown": SourceFormat.MARKDOWN,
    ".pdf": SourceFormat.PDF,
    ".json": SourceFormat.JSON,
}
MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def load_document(filename: str, content: bytes, *, max_bytes: int) -> LoadedDocument:
    suffix = Path(filename).suffix.lower()
    source_format = EXTENSION_FORMATS.get(suffix)
    if source_format is None:
        raise UnsupportedDocumentFormatError(f"Unsupported document extension: {suffix}")
    if not content:
        raise EmptyDocumentError("Document is empty")
    if len(content) > max_bytes:
        raise DocumentTooLargeError(
            f"Document exceeds the {max_bytes}-byte ingestion limit"
        )

    if source_format is SourceFormat.TXT:
        sections = _load_text(content)
    elif source_format is SourceFormat.MARKDOWN:
        sections = _load_markdown(content)
    elif source_format is SourceFormat.PDF:
        sections = _load_pdf(content)
    else:
        sections = _load_json(content)

    if not sections or not any(section.content.strip() for section in sections):
        raise EmptyDocumentError("Document contains no extractable text")
    return LoadedDocument(
        source_format=source_format,
        byte_size=len(content),
        sections=sections,
    )


def _decode_utf8(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise MalformedDocumentError("Document is not valid UTF-8") from error


def _load_text(content: bytes) -> list[ExtractedSection]:
    text = _decode_utf8(content)
    if not text.strip():
        return []
    return [
        ExtractedSection(
            content=text,
            source_reference="text",
            source_start_offset=0,
            source_end_offset=len(text),
        )
    ]


def _load_markdown(content: bytes) -> list[ExtractedSection]:
    text = _decode_utf8(content)
    sections: list[ExtractedSection] = []
    heading_stack: list[str] = []
    section_path: list[str] = []
    section_lines: list[str] = []
    section_start = 0
    offset = 0

    def flush(end_offset: int) -> None:
        section_text = "".join(section_lines)
        if section_text.strip():
            reference = "/".join(section_path) if section_path else "preamble"
            sections.append(
                ExtractedSection(
                    content=section_text,
                    section_path=section_path.copy(),
                    source_reference=f"markdown:{reference}",
                    source_start_offset=section_start,
                    source_end_offset=end_offset,
                )
            )

    for line in text.splitlines(keepends=True):
        match = MARKDOWN_HEADING.match(line.rstrip("\r\n"))
        if match:
            flush(offset)
            level = len(match.group(1))
            title = match.group(2).strip()
            heading_stack[level - 1 :] = [title]
            section_path = heading_stack.copy()
            section_lines = [line]
            section_start = offset
        else:
            section_lines.append(line)
        offset += len(line)
    flush(len(text))
    return sections


def _load_pdf(content: bytes) -> list[ExtractedSection]:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise MalformedDocumentError("Encrypted PDFs are not supported")
        sections: list[ExtractedSection] = []
        virtual_offset = 0
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if page_text.strip():
                sections.append(
                    ExtractedSection(
                        content=page_text,
                        page_number=page_number,
                        source_reference=f"page:{page_number}",
                        source_start_offset=virtual_offset,
                        source_end_offset=virtual_offset + len(page_text),
                    )
                )
                virtual_offset += len(page_text)
        return sections
    except MalformedDocumentError:
        raise
    except (PdfReadError, OSError, ValueError) as error:
        raise MalformedDocumentError("PDF could not be parsed") from error


def _escape_json_pointer(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _load_json(content: bytes) -> list[ExtractedSection]:
    text = _decode_utf8(content)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise MalformedDocumentError("JSON could not be parsed") from error

    sections: list[ExtractedSection] = []
    virtual_offset = 0

    def visit(value: Any, pointer: str) -> None:
        nonlocal virtual_offset
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, f"{pointer}/{_escape_json_pointer(str(key))}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, f"{pointer}/{index}")
        elif isinstance(value, str) and value.strip():
            sections.append(
                ExtractedSection(
                    content=value,
                    source_reference=pointer or "/",
                    source_start_offset=virtual_offset,
                    source_end_offset=virtual_offset + len(value),
                )
            )
            virtual_offset += len(value)
        elif isinstance(value, (int, float, bool)):
            rendered = json.dumps(value)
            sections.append(
                ExtractedSection(
                    content=rendered,
                    source_reference=pointer or "/",
                    source_start_offset=virtual_offset,
                    source_end_offset=virtual_offset + len(rendered),
                )
            )
            virtual_offset += len(rendered)

    visit(payload, "")
    return sections
