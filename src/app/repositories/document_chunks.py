"""Atomic JSON persistence for tenant-scoped document chunks."""

import hashlib
import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from app.models.crm import UserRole
from app.models.document import DocumentChunk, StoredDocumentChunks
from app.services.document_errors import DocumentPersistenceError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CHUNK_DIRECTORY = PROJECT_ROOT / "data" / "chunks"


class DocumentChunkRepository:
    def __init__(self, data_directory: Path = DEFAULT_CHUNK_DIRECTORY) -> None:
        self._data_directory = data_directory

    @staticmethod
    def _storage_key(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def _document_path(self, tenant_id: str, document_id: str) -> Path:
        tenant_key = self._storage_key(tenant_id)
        document_key = self._storage_key(document_id)
        return self._data_directory / tenant_key / f"{document_key}.json"

    def load(self, tenant_id: str, document_id: str) -> StoredDocumentChunks | None:
        path = self._document_path(tenant_id, document_id)
        if not path.exists():
            return None
        try:
            stored = StoredDocumentChunks.model_validate_json(
                path.read_text(encoding="utf-8")
            )
            if (
                stored.metadata.tenant_id != tenant_id
                or stored.metadata.document_id != document_id
            ):
                raise DocumentPersistenceError(
                    "Stored chunk identity does not match its storage location"
                )
            return stored
        except (OSError, ValidationError, ValueError) as error:
            raise DocumentPersistenceError("Stored chunk data could not be read") from error

    def get_chunks(
        self,
        tenant_id: str,
        document_id: str,
        role: UserRole,
    ) -> list[DocumentChunk]:
        stored = self.load(tenant_id, document_id)
        if stored is None or role not in stored.metadata.allowed_roles:
            return []
        return stored.chunks

    def list_documents(
        self,
        tenant_id: str,
        role: UserRole,
    ) -> list[StoredDocumentChunks]:
        tenant_directory = self._data_directory / self._storage_key(tenant_id)
        if not tenant_directory.exists():
            return []
        visible: list[StoredDocumentChunks] = []
        for path in sorted(tenant_directory.glob("*.json")):
            try:
                stored = StoredDocumentChunks.model_validate_json(
                    path.read_text(encoding="utf-8")
                )
            except (OSError, ValidationError, ValueError) as error:
                raise DocumentPersistenceError(
                    "Stored chunk data could not be read"
                ) from error
            if (
                stored.metadata.tenant_id == tenant_id
                and role in stored.metadata.allowed_roles
            ):
                visible.append(stored)
        return visible

    def replace(self, stored: StoredDocumentChunks) -> None:
        self._validate_consistency(stored)
        path = self._document_path(
            stored.metadata.tenant_id,
            stored.metadata.document_id,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.stem}-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(stored.model_dump_json(indent=2))
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, path)
        except OSError as error:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise DocumentPersistenceError("Chunk data could not be persisted") from error

    def delete(self, tenant_id: str, document_id: str) -> bool:
        path = self._document_path(tenant_id, document_id)
        try:
            if not path.exists():
                return False
            path.unlink()
            return True
        except OSError as error:
            raise DocumentPersistenceError("Stored chunk data could not be deleted") from error

    @staticmethod
    def _validate_consistency(stored: StoredDocumentChunks) -> None:
        metadata = stored.metadata
        for chunk in stored.chunks:
            if (
                chunk.tenant_id != metadata.tenant_id
                or chunk.source_document_id != metadata.document_id
                or chunk.version != metadata.version
                or chunk.allowed_roles != metadata.allowed_roles
                or chunk.source_uri != metadata.source_uri
            ):
                raise DocumentPersistenceError(
                    "Chunk metadata does not match its trusted document metadata"
                )
