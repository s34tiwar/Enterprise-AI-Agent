"""Generate deterministic synthetic enterprise knowledge documents."""

import json
from datetime import UTC, datetime
from pathlib import Path

from app.models.crm import UserRole
from app.models.document import DocumentType, EnterpriseDocument

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "documents" / "documents.json"


def build_documents() -> list[EnterpriseDocument]:
    return [
        EnterpriseDocument(
            document_id="DOC-1001",
            tenant_id="TENANT-001",
            title="Missing Documentation Procedure for Disability Claims",
            document_type=DocumentType.PROCEDURE,
            content=(
                "When an attending physician statement is missing, the assigned adjuster "
                "must record the missing item and send the claimant a reminder within three "
                "business days. The claim remains in pending-information status until the "
                "statement is received and validated. If the document remains outstanding "
                "for ten business days, the adjuster must contact the medical provider and "
                "escalate the case to a claims manager. Customer-service staff may explain "
                "the missing requirement but must not make a coverage decision."
            ),
            source_uri="kb://tenant-001/claims/disability/missing-documentation",
            version="2.1",
            effective_at=datetime(2026, 1, 15, tzinfo=UTC),
            updated_at=datetime(2026, 8, 20, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
            tags=["disability", "missing-documentation", "claim-delay"],
        ),
        EnterpriseDocument(
            document_id="DOC-1002",
            tenant_id="TENANT-001",
            title="Claim Status Communication FAQ",
            document_type=DocumentType.FAQ,
            content=(
                "Employees may provide factual status updates using information already "
                "recorded in the claim and case systems. For pending-information claims, "
                "state which document is outstanding, when the latest reminder was sent, "
                "and the next scheduled follow-up. Do not promise an approval date or "
                "interpret policy coverage. Route coverage questions to an adjuster and "
                "escalated complaints to a claims manager."
            ),
            source_uri="kb://tenant-001/customer-service/claim-status-faq",
            version="1.4",
            effective_at=datetime(2026, 2, 1, tzinfo=UTC),
            updated_at=datetime(2026, 7, 10, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
            tags=["customer-service", "status-update", "faq"],
        ),
        EnterpriseDocument(
            document_id="DOC-1003",
            tenant_id="TENANT-001",
            title="Beneficiary Identity Verification Policy",
            document_type=DocumentType.POLICY,
            content=(
                "Life-claim payments require verified beneficiary identity before approval. "
                "A mismatch in legal name, date of birth, government identification, or "
                "banking ownership must be referred to Compliance. The claim must remain "
                "under review while verification is incomplete. Only claims managers and "
                "compliance officers may access the verification evidence or clear the "
                "review hold. All decisions must be documented in the case audit history."
            ),
            source_uri="kb://tenant-001/compliance/beneficiary-verification",
            version="3.0",
            effective_at=datetime(2026, 3, 1, tzinfo=UTC),
            updated_at=datetime(2026, 9, 5, tzinfo=UTC),
            authorized_roles=[
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
            tags=["life-claim", "beneficiary", "identity-verification", "compliance"],
        ),
        EnterpriseDocument(
            document_id="DOC-2001",
            tenant_id="TENANT-002",
            title="Employer Statement Review Procedure",
            document_type=DocumentType.PROCEDURE,
            content=(
                "Disability employer statements must include the claimant's role, final date "
                "worked, regular schedule, salary, and expected return-to-work information. "
                "If a required field is incomplete, mark the claim as pending information "
                "and request a corrected statement. The request must identify the missing "
                "fields and provide a secure resubmission channel. Escalate after two failed "
                "follow-ups or when the service deadline is at risk."
            ),
            source_uri="kb://tenant-002/claims/disability/employer-statement",
            version="2.3",
            effective_at=datetime(2026, 1, 20, tzinfo=UTC),
            updated_at=datetime(2026, 9, 18, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
            tags=["disability", "employer-statement", "missing-documentation"],
        ),
        EnterpriseDocument(
            document_id="DOC-2002",
            tenant_id="TENANT-002",
            title="Health Claim Payment FAQ",
            document_type=DocumentType.FAQ,
            content=(
                "A paid claim has completed adjudication and payment processing. Employees "
                "may confirm the payment date, approved amount, and delivery method shown in "
                "the claim record. Electronic payments may require additional bank processing "
                "time. If the customer reports that payment has not arrived after five "
                "business days, open a payment-trace case and assign it to an adjuster."
            ),
            source_uri="kb://tenant-002/customer-service/health-payment-faq",
            version="1.2",
            effective_at=datetime(2026, 4, 1, tzinfo=UTC),
            updated_at=datetime(2026, 8, 12, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
            tags=["health", "payment", "customer-service", "faq"],
        ),
        EnterpriseDocument(
            document_id="DOC-2003",
            tenant_id="TENANT-002",
            title="Explaining Travel Claim Denials",
            document_type=DocumentType.KNOWLEDGE_ARTICLE,
            content=(
                "A denial explanation must identify the relevant policy exclusion and connect "
                "it to the documented facts without introducing unsupported assumptions. "
                "Customer-service representatives may read the recorded decision but may not "
                "reinterpret it. Requests for reconsideration must be recorded as a new case "
                "and routed to a claims manager. Compliance review is required if the customer "
                "alleges discrimination, privacy misuse, or inconsistent policy application."
            ),
            source_uri="kb://tenant-002/claims/travel/denial-explanations",
            version="1.5",
            effective_at=datetime(2026, 2, 10, tzinfo=UTC),
            updated_at=datetime(2026, 6, 30, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
            tags=["travel", "denial", "policy-exclusion", "communication"],
        ),
    ]


def main() -> None:
    documents = build_documents()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = [document.model_dump(mode="json") for document in documents]
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(documents)} enterprise documents in {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
