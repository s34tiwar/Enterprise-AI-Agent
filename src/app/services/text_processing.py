"""Deterministic cleanup that preserves headings and paragraph boundaries."""

import re
import unicodedata

from app.models.document import ExtractedSection

EXCESS_BLANK_LINES = re.compile(r"\n{3,}")
EXTRACTION_ARTIFACTS = str.maketrans(
    {
        "\x00": "",
        "\u200b": "",
        "\u00ad": "",
        "\f": "\n",
        "\u00a0": " ",
    }
)


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.translate(EXTRACTION_ARTIFACTS)
    lines = [line.expandtabs(4).rstrip() for line in normalized.split("\n")]
    normalized = "\n".join(lines)
    normalized = EXCESS_BLANK_LINES.sub("\n\n", normalized)
    return normalized.strip()


def normalize_sections(sections: list[ExtractedSection]) -> list[ExtractedSection]:
    normalized_sections: list[ExtractedSection] = []
    for section in sections:
        content = normalize_text(section.content)
        if not content:
            continue
        normalized_sections.append(section.model_copy(update={"content": content}))
    return normalized_sections
