from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    ExtractedSection,
)
from app.services.document_chunking import chunk_sections


def section(content: str, **overrides: object) -> ExtractedSection:
    values: dict[str, object] = {
        "content": content,
        "source_reference": "test",
        "source_start_offset": 0,
        "source_end_offset": len(content),
    }
    values.update(overrides)
    return ExtractedSection.model_validate(values)


def test_fixed_chunking_enforces_size_and_overlap() -> None:
    fragments = chunk_sections(
        [section("abcdefghijklmnopqrstuvwxyz")],
        ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=10,
            chunk_overlap=2,
        ),
    )

    assert [fragment.content for fragment in fragments] == [
        "abcdefghij",
        "ijklmnopqr",
        "qrstuvwxyz",
    ]
    assert fragments[0].content[-2:] == fragments[1].content[:2]
    assert all(len(fragment.content) <= 10 for fragment in fragments)


def test_recursive_chunking_prefers_paragraph_boundaries() -> None:
    text = "First short paragraph.\n\nSecond short paragraph.\n\nThird paragraph."
    fragments = chunk_sections(
        [section(text)],
        ChunkingConfig(
            strategy=ChunkingStrategy.RECURSIVE,
            chunk_size=35,
            chunk_overlap=5,
        ),
    )

    assert len(fragments) >= 2
    assert all(len(fragment.content) <= 35 for fragment in fragments)
    assert fragments[0].content.endswith("paragraph.")


def test_chunking_preserves_markdown_heading_and_pdf_page_metadata() -> None:
    fragments = chunk_sections(
        [
            section(
                "# Claims\nMissing document procedure",
                page_number=3,
                section_path=["Claims"],
                source_reference="page:3",
            )
        ],
        ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=100,
            chunk_overlap=0,
        ),
    )

    assert fragments[0].page_number == 3
    assert fragments[0].section_path == ["Claims"]
    assert fragments[0].source_reference == "page:3"


def test_chunking_prevents_empty_and_duplicate_fragments() -> None:
    duplicate = section("same content", source_reference="same")
    fragments = chunk_sections(
        [duplicate, duplicate],
        ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=100,
            chunk_overlap=0,
        ),
    )

    assert [fragment.content for fragment in fragments] == ["same content"]


def test_strategies_produce_measurably_different_boundaries() -> None:
    text = "Alpha paragraph has useful content.\n\nBeta paragraph also has useful content."
    fixed = chunk_sections(
        [section(text)],
        ChunkingConfig(
            strategy=ChunkingStrategy.FIXED,
            chunk_size=45,
            chunk_overlap=5,
        ),
    )
    recursive = chunk_sections(
        [section(text)],
        ChunkingConfig(
            strategy=ChunkingStrategy.RECURSIVE,
            chunk_size=45,
            chunk_overlap=5,
        ),
    )

    assert [chunk.content for chunk in fixed] != [
        chunk.content for chunk in recursive
    ]
