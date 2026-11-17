import json
from pathlib import Path

from app.models.document import DocumentType, EnterpriseDocument

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOCUMENT_DATA_PATH = PROJECT_ROOT / "data" / "documents" / "documents.json"


def test_synthetic_documents_are_valid_and_tenant_scoped() -> None:
    raw_documents = json.loads(DOCUMENT_DATA_PATH.read_text(encoding="utf-8"))
    documents = [
        EnterpriseDocument.model_validate(record) for record in raw_documents
    ]

    assert len(documents) == 6

    document_keys = {
        (document.tenant_id, document.document_id) for document in documents
    }
    assert len(document_keys) == len(documents)
    assert {document.tenant_id for document in documents} == {
        "TENANT-001",
        "TENANT-002",
    }
    assert {document.document_type for document in documents} == {
        DocumentType.POLICY,
        DocumentType.PROCEDURE,
        DocumentType.FAQ,
        DocumentType.KNOWLEDGE_ARTICLE,
    }
    assert all(document.authorized_roles for document in documents)
    assert all(document.tags for document in documents)
