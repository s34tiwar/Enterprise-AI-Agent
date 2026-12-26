from app.models.document import ExtractedSection
from app.services.text_processing import normalize_sections, normalize_text


def test_normalization_preserves_paragraphs_headings_and_unicode() -> None:
    text = "# Café\r\n\r\n\r\nPolicy\u00a0text\u200b with résumé.\x00\r\n"

    normalized = normalize_text(text)

    assert normalized == "# Café\n\nPolicy text with résumé."


def test_normalization_removes_extraction_control_artifacts() -> None:
    assert normalize_text("first\f\fsecond\u00ad") == "first\n\nsecond"


def test_normalize_sections_drops_empty_sections_and_keeps_references() -> None:
    sections = [
        ExtractedSection(
            content="\x00",
            source_reference="page:1",
            source_start_offset=0,
            source_end_offset=1,
        ),
        ExtractedSection(
            content="Useful text\r\n",
            page_number=2,
            source_reference="page:2",
            source_start_offset=2,
            source_end_offset=15,
        ),
    ]

    normalized = normalize_sections(sections)

    assert len(normalized) == 1
    assert normalized[0].content == "Useful text"
    assert normalized[0].page_number == 2
    assert normalized[0].source_reference == "page:2"
