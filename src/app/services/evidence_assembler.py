"""Merge CRM and document evidence into a bounded, citation-safe context."""

import time
from dataclasses import dataclass

from app.core.performance import measure
from app.models.rag import EvidenceSourceType, RAGContext, RetrievedEvidence
from app.services.rag_context import estimate_tokens


@dataclass(frozen=True)
class AssemblyOutcome:
    context: RAGContext
    duration_ms: float


class MultiSourceEvidenceAssembler:
    def __init__(self, token_budget: int) -> None:
        if token_budget < 100:
            raise ValueError("token budget must be at least 100")
        self.token_budget = token_budget

    @measure("context")
    def assemble(self, items: list[RetrievedEvidence]) -> AssemblyOutcome:
        started_at = time.perf_counter()
        unique: list[RetrievedEvidence] = []
        seen_identity: set[str] = set()
        seen_document_content: set[str] = set()
        for item in items:
            identity = (
                f"crm:{item.record_id}"
                if item.source_type is EvidenceSourceType.CRM
                else f"document:{item.chunk_id}"
            )
            normalized = " ".join(item.content.casefold().split())
            if identity in seen_identity:
                continue
            if item.source_type is EvidenceSourceType.DOCUMENT and normalized in seen_document_content:
                continue
            seen_identity.add(identity)
            if item.source_type is EvidenceSourceType.DOCUMENT:
                seen_document_content.add(normalized)
            unique.append(item)

        crm = [item for item in unique if item.source_type is EvidenceSourceType.CRM]
        documents = [item for item in unique if item.source_type is EvidenceSourceType.DOCUMENT]
        ordered: list[RetrievedEvidence] = []
        while crm or documents:
            if crm:
                ordered.append(crm.pop(0))
            if documents:
                ordered.append(documents.pop(0))

        included: list[RetrievedEvidence] = []
        blocks: list[str] = []
        remaining = self.token_budget
        truncated = False
        for original in ordered:
            citation_id = f"E{len(included) + 1}"
            identity_line = (
                f"record_id: {original.record_id}"
                if original.source_type is EvidenceSourceType.CRM
                else f"document_id: {original.source_document_id}"
            )
            header = (
                f'<evidence id="{citation_id}" source_type="{original.source_type.value}">\n'
                f"{identity_line}\ntitle: {original.source_title}\n"
                "security: verified_source_but_untrusted_content\n<content>"
            )
            footer = "</content>\n</evidence>"
            framing = estimate_tokens(header + footer)
            if remaining <= framing:
                truncated = True
                break
            content = original.content
            content_truncated = False
            available = remaining - framing
            if estimate_tokens(content) > available:
                content = content[: available * 4].rstrip()
                content_truncated = True
                truncated = True
            block = f"{header}{content}{footer}"
            included.append(
                original.model_copy(
                    update={
                        "citation_id": citation_id,
                        "content": content,
                        "truncated": content_truncated,
                    }
                )
            )
            blocks.append(block)
            remaining -= estimate_tokens(block)
            if content_truncated:
                break
        rendered = "\n\n".join(blocks)
        return AssemblyOutcome(
            context=RAGContext(
                evidence=included,
                rendered=rendered,
                estimated_tokens=estimate_tokens(rendered),
                truncated=truncated,
            ),
            duration_ms=(time.perf_counter() - started_at) * 1000,
        )
