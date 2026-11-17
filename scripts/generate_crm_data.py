"""Generate deterministic synthetic CRM data for local development."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.models.crm import (
    CRMCase,
    CRMModel,
    CasePriority,
    CaseStatus,
    Claim,
    ClaimStatus,
    Customer,
    CustomerSegment,
    UserRole,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIRECTORY = PROJECT_ROOT / "data" / "crm"


def build_customers() -> list[Customer]:
    return [
        Customer(
            customer_id="CUST-1001",
            tenant_id="TENANT-001",
            first_name="Maya",
            last_name="Chen",
            email="maya.chen@example.com",
            segment=CustomerSegment.PREMIUM,
            created_at=datetime(2024, 2, 12, 14, 30, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
        ),
        Customer(
            customer_id="CUST-1002",
            tenant_id="TENANT-001",
            first_name="Daniel",
            last_name="Okafor",
            email="daniel.okafor@example.com",
            segment=CustomerSegment.STANDARD,
            created_at=datetime(2024, 6, 4, 9, 15, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
            ],
        ),
        Customer(
            customer_id="CUST-1003",
            tenant_id="TENANT-001",
            first_name="Priya",
            last_name="Shah",
            email="priya.shah@example.com",
            segment=CustomerSegment.CORPORATE,
            created_at=datetime(2023, 11, 20, 16, 45, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
        Customer(
            customer_id="CUST-2001",
            tenant_id="TENANT-002",
            first_name="Elena",
            last_name="Garcia",
            email="elena.garcia@example.com",
            segment=CustomerSegment.PREMIUM,
            created_at=datetime(2024, 1, 8, 11, 0, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
        ),
        Customer(
            customer_id="CUST-2002",
            tenant_id="TENANT-002",
            first_name="Marcus",
            last_name="Lee",
            email="marcus.lee@example.com",
            segment=CustomerSegment.STANDARD,
            created_at=datetime(2024, 8, 19, 13, 20, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
            ],
        ),
        Customer(
            customer_id="CUST-2003",
            tenant_id="TENANT-002",
            first_name="Amina",
            last_name="Yusuf",
            email="amina.yusuf@example.com",
            segment=CustomerSegment.CORPORATE,
            created_at=datetime(2023, 9, 27, 10, 10, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
    ]


def build_claims() -> list[Claim]:
    claims_roles = [
        UserRole.CLAIMS_ADJUSTER,
        UserRole.CLAIMS_MANAGER,
        UserRole.COMPLIANCE_OFFICER,
    ]

    return [
        Claim(
            claim_id="CLM-1001",
            tenant_id="TENANT-001",
            customer_id="CUST-1001",
            policy_number="POL-1001",
            claim_type="disability",
            status=ClaimStatus.PENDING_INFORMATION,
            amount_claimed=Decimal("12500.50"),
            filed_at=datetime(2026, 9, 28, 14, 5, tzinfo=UTC),
            updated_at=datetime(2026, 10, 7, 16, 40, tzinfo=UTC),
            assigned_adjuster_id="USR-1101",
            delay_reason="Attending physician statement has not been received.",
            authorized_roles=claims_roles,
        ),
        Claim(
            claim_id="CLM-1002",
            tenant_id="TENANT-001",
            customer_id="CUST-1002",
            policy_number="POL-1002",
            claim_type="travel",
            status=ClaimStatus.APPROVED,
            amount_claimed=Decimal("1840.75"),
            filed_at=datetime(2026, 8, 11, 12, 25, tzinfo=UTC),
            updated_at=datetime(2026, 8, 18, 15, 10, tzinfo=UTC),
            assigned_adjuster_id="USR-1102",
            authorized_roles=claims_roles,
        ),
        Claim(
            claim_id="CLM-1003",
            tenant_id="TENANT-001",
            customer_id="CUST-1003",
            policy_number="POL-1003",
            claim_type="life",
            status=ClaimStatus.UNDER_REVIEW,
            amount_claimed=Decimal("250000.00"),
            filed_at=datetime(2026, 9, 3, 9, 30, tzinfo=UTC),
            updated_at=datetime(2026, 10, 9, 18, 15, tzinfo=UTC),
            assigned_adjuster_id="USR-1103",
            delay_reason="Beneficiary identity verification requires compliance review.",
            authorized_roles=[
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
        Claim(
            claim_id="CLM-2001",
            tenant_id="TENANT-002",
            customer_id="CUST-2001",
            policy_number="POL-2001",
            claim_type="health",
            status=ClaimStatus.PAID,
            amount_claimed=Decimal("3275.20"),
            filed_at=datetime(2026, 7, 14, 10, 0, tzinfo=UTC),
            updated_at=datetime(2026, 7, 22, 13, 35, tzinfo=UTC),
            assigned_adjuster_id="USR-2201",
            authorized_roles=claims_roles,
        ),
        Claim(
            claim_id="CLM-2002",
            tenant_id="TENANT-002",
            customer_id="CUST-2002",
            policy_number="POL-2002",
            claim_type="disability",
            status=ClaimStatus.PENDING_INFORMATION,
            amount_claimed=Decimal("8600.00"),
            filed_at=datetime(2026, 10, 2, 8, 50, tzinfo=UTC),
            updated_at=datetime(2026, 10, 12, 11, 45, tzinfo=UTC),
            assigned_adjuster_id="USR-2202",
            delay_reason="Employer statement is incomplete and requires resubmission.",
            authorized_roles=claims_roles,
        ),
        Claim(
            claim_id="CLM-2003",
            tenant_id="TENANT-002",
            customer_id="CUST-2003",
            policy_number="POL-2003",
            claim_type="travel",
            status=ClaimStatus.DENIED,
            amount_claimed=Decimal("4900.00"),
            filed_at=datetime(2026, 6, 6, 17, 20, tzinfo=UTC),
            updated_at=datetime(2026, 6, 16, 14, 0, tzinfo=UTC),
            assigned_adjuster_id="USR-2203",
            authorized_roles=[
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
    ]


def build_cases() -> list[CRMCase]:
    return [
        CRMCase(
            case_id="CASE-1001",
            tenant_id="TENANT-001",
            customer_id="CUST-1001",
            claim_id="CLM-1001",
            subject="Disability claim delayed",
            description="Customer requested an update after the physician statement remained outstanding.",
            status=CaseStatus.IN_PROGRESS,
            priority=CasePriority.HIGH,
            owner_id="USR-1101",
            created_at=datetime(2026, 10, 4, 13, 10, tzinfo=UTC),
            updated_at=datetime(2026, 10, 7, 16, 40, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
        ),
        CRMCase(
            case_id="CASE-1002",
            tenant_id="TENANT-001",
            customer_id="CUST-1002",
            claim_id="CLM-1002",
            subject="Travel reimbursement confirmation",
            description="Customer requested confirmation that the approved reimbursement was scheduled.",
            status=CaseStatus.RESOLVED,
            priority=CasePriority.LOW,
            owner_id="USR-1102",
            created_at=datetime(2026, 8, 17, 10, 5, tzinfo=UTC),
            updated_at=datetime(2026, 8, 18, 15, 15, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
            ],
        ),
        CRMCase(
            case_id="CASE-1003",
            tenant_id="TENANT-001",
            customer_id="CUST-1003",
            claim_id="CLM-1003",
            subject="Beneficiary verification escalation",
            description="Compliance review is required before the beneficiary can be verified.",
            status=CaseStatus.ESCALATED,
            priority=CasePriority.CRITICAL,
            owner_id="USR-1103",
            created_at=datetime(2026, 9, 18, 14, 50, tzinfo=UTC),
            updated_at=datetime(2026, 10, 9, 18, 15, tzinfo=UTC),
            authorized_roles=[
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
        CRMCase(
            case_id="CASE-2001",
            tenant_id="TENANT-002",
            customer_id="CUST-2001",
            claim_id="CLM-2001",
            subject="Health claim payment confirmation",
            description="Customer requested confirmation of the completed claim payment.",
            status=CaseStatus.RESOLVED,
            priority=CasePriority.LOW,
            owner_id="USR-2201",
            created_at=datetime(2026, 7, 21, 9, 40, tzinfo=UTC),
            updated_at=datetime(2026, 7, 22, 13, 40, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
            ],
        ),
        CRMCase(
            case_id="CASE-2002",
            tenant_id="TENANT-002",
            customer_id="CUST-2002",
            claim_id="CLM-2002",
            subject="Employer statement requires resubmission",
            description="The submitted employer statement is missing the final date worked.",
            status=CaseStatus.OPEN,
            priority=CasePriority.HIGH,
            owner_id="USR-2202",
            created_at=datetime(2026, 10, 10, 15, 30, tzinfo=UTC),
            updated_at=datetime(2026, 10, 12, 11, 45, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_ADJUSTER,
                UserRole.CLAIMS_MANAGER,
            ],
        ),
        CRMCase(
            case_id="CASE-2003",
            tenant_id="TENANT-002",
            customer_id="CUST-2003",
            claim_id="CLM-2003",
            subject="Travel claim denial explanation",
            description="Customer requested a written explanation of the policy exclusion used in the decision.",
            status=CaseStatus.RESOLVED,
            priority=CasePriority.MEDIUM,
            owner_id="USR-2203",
            created_at=datetime(2026, 6, 15, 12, 10, tzinfo=UTC),
            updated_at=datetime(2026, 6, 16, 14, 10, tzinfo=UTC),
            authorized_roles=[
                UserRole.CUSTOMER_SERVICE,
                UserRole.CLAIMS_MANAGER,
                UserRole.COMPLIANCE_OFFICER,
            ],
        ),
    ]


def write_records(filename: str, records: Sequence[CRMModel]) -> None:
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIRECTORY / filename
    payload = [record.model_dump(mode="json") for record in records]
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    customers = build_customers()
    claims = build_claims()
    cases = build_cases()

    write_records("customers.json", customers)
    write_records("claims.json", claims)
    write_records("cases.json", cases)

    print(
        f"Generated {len(customers)} customers, "
        f"{len(claims)} claims, and {len(cases)} cases in {OUTPUT_DIRECTORY}"
    )


if __name__ == "__main__":
    main()
