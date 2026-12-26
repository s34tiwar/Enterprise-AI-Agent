"""Ingest the six synthetic knowledge documents and print measurable statistics."""

import argparse
import json
from pathlib import Path

from app.core.config import Settings
from app.models.document import (
    ChunkingConfig,
    ChunkingStrategy,
    EnterpriseDocument,
    TrustedDocumentMetadata,
)
from app.repositories.document_chunks import DocumentChunkRepository
from app.services.document_ingestion import DocumentIngestionService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCUMENT_PATH = PROJECT_ROOT / "data" / "documents" / "documents.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=PROJECT_ROOT / "data" / "chunks",
    )
    parser.add_argument(
        "--strategy",
        choices=[strategy.value for strategy in ChunkingStrategy],
        default=ChunkingStrategy.RECURSIVE.value,
    )
    parser.add_argument("--chunk-size", type=int, default=250)
    parser.add_argument("--chunk-overlap", type=int, default=40)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    raw_documents = json.loads(DOCUMENT_PATH.read_text(encoding="utf-8"))
    documents = [
        EnterpriseDocument.model_validate(document) for document in raw_documents
    ]
    repository = DocumentChunkRepository(args.output_directory)
    service = DocumentIngestionService(
        repository,
        Settings(_env_file=None, ingestion_max_file_bytes=5 * 1024 * 1024),
    )
    config = ChunkingConfig(
        strategy=ChunkingStrategy(args.strategy),
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
    )

    results = []
    for document in documents:
        result = service.ingest_document(
            metadata=TrustedDocumentMetadata.from_enterprise_document(document),
            filename=f"{document.document_id}.txt",
            content=document.content.encode("utf-8"),
            chunking=config,
        )
        statistics = result.statistics
        if statistics is None:
            continue
        results.append(
            {
                "document_id": document.document_id,
                "status": result.status,
                **statistics.model_dump(mode="json"),
            }
        )

    total_chunks = sum(result["chunk_count"] for result in results)
    total_characters = sum(result["normalized_characters"] for result in results)
    total_chunk_characters = sum(
        result["average_chunk_characters"] * result["chunk_count"]
        for result in results
    )
    report = {
        "strategy": config.strategy,
        "chunk_size": config.chunk_size,
        "chunk_overlap": config.chunk_overlap,
        "document_count": len(results),
        "total_chunks": total_chunks,
        "total_normalized_characters": total_characters,
        "total_chunk_characters": int(total_chunk_characters),
        "average_chunk_characters": (
            total_chunk_characters / total_chunks if total_chunks else 0
        ),
        "documents": results,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
