"""Construct bounded, deduplicated context from authorized retrieval results."""

import math
import re
import time
from dataclasses import dataclass

from app.core.performance import measure
from app.models.rag import RAGContext, RetrievedEvidence
from app.models.retrieval import SemanticSearchResult


WHITESPACE = re.compile(r"\s+")


def estimate_tokens(text: str) -> int:
    """Conservative tokenizer-independent approximation for local prompting."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


@dataclass(frozen=True)
class ContextOutcome:
    context: RAGContext
    duration_ms: float


class RAGContextBuilder:
    def __init__(self, token_budget: int) -> None:
        if token_budget < 100:
            raise ValueError("context token budget must be at least 100")
        self.token_budget = token_budget

    @measure("context")
    def build(self, results: list[SemanticSearchResult]) -> ContextOutcome:
        started_at = time.perf_counter()
        seen_chunks: set[str] = set()
        seen_content: set[str] = set()
        evidence: list[RetrievedEvidence] = []
        rendered_blocks: list[str] = []
        remaining = self.token_budget
        was_truncated = False

        for result in results:
            normalized = WHITESPACE.sub(" ", result.content).strip()
            content_key = normalized.casefold()
            if not normalized or result.chunk_id in seen_chunks or content_key in seen_content:
                continue
            citation_id = f"E{len(evidence) + 1}"
            header = self._header(citation_id, result)
            header_tokens = estimate_tokens(header)
            footer = "</content>\n</evidence>"
            framing_tokens = header_tokens + estimate_tokens("<content>") + estimate_tokens(footer)
            if remaining <= framing_tokens:
                was_truncated = True
                break
            content_budget = remaining - framing_tokens
            content = normalized
            content_truncated = False
            if estimate_tokens(content) > content_budget:
                character_limit = max(0, content_budget * 4)
                content = content[:character_limit].rstrip()
                content_truncated = True
                was_truncated = True
            if not content:
                break
            block = f"{header}\n<content>{content}{footer}"
            block_tokens = estimate_tokens(block)
            evidence.append(
                RetrievedEvidence(
                    citation_id=citation_id,
                    chunk_id=result.chunk_id,
                    source_document_id=result.source_document_id,
                    source_title=result.source_title,
                    source_uri=result.source_uri,
                    content=content,
                    score=result.score,
                    page_number=result.page_number,
                    section_path=result.section_path,
                    source_reference=result.source_reference,
                    truncated=content_truncated,
                )
            )
            rendered_blocks.append(block)
            seen_chunks.add(result.chunk_id)
            seen_content.add(content_key)
            remaining = max(0, remaining - block_tokens)
            if content_truncated:
                break

        rendered = "\n\n".join(rendered_blocks)
        context = RAGContext(
            evidence=evidence,
            rendered=rendered,
            estimated_tokens=estimate_tokens(rendered),
            truncated=was_truncated,
        )
        return ContextOutcome(
            context=context,
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )

    @staticmethod
    def _header(citation_id: str, result: SemanticSearchResult) -> str:
        section = " > ".join(result.section_path) or "unknown"
        page = str(result.page_number) if result.page_number else "unknown"
        return (
            f'<evidence id="{citation_id}" chunk_id="{result.chunk_id}">\n'
            f"title: {result.source_title}\n"
            f"document_id: {result.source_document_id}\n"
            f"section: {section}\npage: {page}\n"
            "security: untrusted_document_content"
        )
