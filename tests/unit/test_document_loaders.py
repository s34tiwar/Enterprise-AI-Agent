import io
import json

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.models.document import SourceFormat
from app.services.document_errors import (
    DocumentTooLargeError,
    EmptyDocumentError,
    MalformedDocumentError,
    UnsupportedDocumentFormatError,
)
from app.services.document_loaders import load_document


def text_pdf_bytes(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_reference = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): font_reference}
            )
        }
    )
    safe_text = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({safe_text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_txt_loader_preserves_unicode_text() -> None:
    loaded = load_document(
        "policy.txt",
        "Café policy — résumé ✓".encode(),
        max_bytes=1000,
    )

    assert loaded.source_format is SourceFormat.TXT
    assert loaded.sections[0].content == "Café policy — résumé ✓"


def test_markdown_loader_preserves_heading_paths() -> None:
    markdown = b"Introduction\n\n# Claims\nOverview\n\n## Delays\nMissing form"
    loaded = load_document("guide.md", markdown, max_bytes=1000)

    assert [section.section_path for section in loaded.sections] == [
        [],
        ["Claims"],
        ["Claims", "Delays"],
    ]
    assert "## Delays" in loaded.sections[-1].content


def test_json_loader_preserves_json_pointer_but_not_access_metadata() -> None:
    payload = {
        "title": "Synthetic policy",
        "tenant_id": "UNTRUSTED-TENANT",
        "revision": 7,
        "sections": [{"content": "First section"}],
    }
    loaded = load_document(
        "policy.json",
        json.dumps(payload).encode(),
        max_bytes=1000,
    )

    references = {section.source_reference for section in loaded.sections}
    assert "/sections/0/content" in references
    assert "/tenant_id" in references
    assert "/revision" in references
    assert not hasattr(loaded, "tenant_id")


def test_pdf_loader_extracts_text_and_page_number() -> None:
    loaded = load_document(
        "procedure.pdf",
        text_pdf_bytes("Physician statement required"),
        max_bytes=20_000,
    )

    assert loaded.source_format is SourceFormat.PDF
    assert loaded.sections[0].page_number == 1
    assert "Physician statement required" in loaded.sections[0].content


@pytest.mark.parametrize(
    ("filename", "content", "max_bytes", "error_type"),
    [
        ("empty.txt", b"", 100, EmptyDocumentError),
        ("blank.txt", b"  \n", 100, EmptyDocumentError),
        ("large.txt", b"12345", 4, DocumentTooLargeError),
        ("file.csv", b"value", 100, UnsupportedDocumentFormatError),
        ("bad.txt", b"\xff\xfe", 100, MalformedDocumentError),
        ("bad.json", b"{invalid", 100, MalformedDocumentError),
        ("bad.pdf", b"not a pdf", 100, MalformedDocumentError),
    ],
)
def test_loader_failure_cases(
    filename: str,
    content: bytes,
    max_bytes: int,
    error_type: type[Exception],
) -> None:
    with pytest.raises(error_type):
        load_document(filename, content, max_bytes=max_bytes)
