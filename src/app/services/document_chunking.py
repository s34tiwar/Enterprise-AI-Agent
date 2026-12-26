"""Deterministic fixed-size and boundary-aware recursive chunking."""

from collections.abc import Callable

from app.models.document import (
    ChunkFragment,
    ChunkingConfig,
    ChunkingStrategy,
    ExtractedSection,
)


def chunk_sections(
    sections: list[ExtractedSection],
    config: ChunkingConfig,
) -> list[ChunkFragment]:
    splitter: Callable[[str, int, int], list[tuple[str, int, int]]]
    if config.strategy is ChunkingStrategy.FIXED:
        splitter = _fixed_chunks
    else:
        splitter = _recursive_chunks

    fragments: list[ChunkFragment] = []
    seen: set[tuple[str, int | None, tuple[str, ...], str | None]] = set()
    for section in sections:
        for content, local_start, local_end in splitter(
            section.content,
            config.chunk_size,
            config.chunk_overlap,
        ):
            key = (
                content,
                section.page_number,
                tuple(section.section_path),
                section.source_reference,
            )
            if not content or key in seen:
                continue
            seen.add(key)
            fragments.append(
                ChunkFragment(
                    content=content,
                    page_number=section.page_number,
                    section_path=section.section_path,
                    source_reference=section.source_reference,
                    source_start_offset=section.source_start_offset + local_start,
                    source_end_offset=section.source_start_offset + local_end,
                )
            )
    return fragments


def _fixed_chunks(text: str, size: int, overlap: int) -> list[tuple[str, int, int]]:
    chunks: list[tuple[str, int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        _append_trimmed(chunks, text, start, end)
        if end == len(text):
            break
        start = end - overlap
    return chunks


def _recursive_chunks(text: str, size: int, overlap: int) -> list[tuple[str, int, int]]:
    chunks: list[tuple[str, int, int]] = []
    start = 0
    while start < len(text):
        maximum_end = min(start + size, len(text))
        end = maximum_end
        if maximum_end < len(text):
            lower_bound = start + max(1, size // 2)
            for separator in ("\n\n", "\n", ". ", " "):
                boundary = text.rfind(separator, lower_bound, maximum_end)
                if boundary >= lower_bound:
                    end = boundary + len(separator)
                    break
        _append_trimmed(chunks, text, start, end)
        if end >= len(text):
            break
        next_start = end - overlap
        start = next_start if next_start > start else end
    return chunks


def _append_trimmed(
    chunks: list[tuple[str, int, int]],
    text: str,
    start: int,
    end: int,
) -> None:
    raw = text[start:end]
    left_trim = len(raw) - len(raw.lstrip())
    right_trimmed = raw.rstrip()
    adjusted_start = start + left_trim
    adjusted_end = start + len(right_trimmed)
    content = text[adjusted_start:adjusted_end]
    if content:
        chunks.append((content, adjusted_start, adjusted_end))
