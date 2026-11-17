from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.crm import Claim


def valid_claim_data() -> dict[str, object]:
    return {
        "claim_id": "CLM-1001",
        "tenant_id": "TENANT-001",
        "customer_id": "CUST-1001",
        "policy_number": "POL-1001",
        "claim_type": "disability",
        "status": "under_review",
        "amount_claimed": "12500.50",
        "currency": "CAD",
        "filed_at": datetime(2026, 10, 1, tzinfo=UTC),
        "updated_at": datetime(2026, 10, 5, tzinfo=UTC),
        "assigned_adjuster_id": "USR-2001",
        "delay_reason": "Waiting for medical documentation",
        "authorized_roles": ["claims_adjuster", "claims_manager"],
    }


def test_claim_accepts_valid_data() -> None:
    claim = Claim.model_validate(valid_claim_data())

    assert claim.claim_id == "CLM-1001"
    assert claim.amount_claimed == Decimal("12500.50")
    assert claim.currency == "CAD"


def test_claim_rejects_updated_at_before_filed_at() -> None:
    payload = valid_claim_data()
    payload["updated_at"] = datetime(2026, 9, 30, tzinfo=UTC)

    with pytest.raises(
        ValidationError,
        match="updated_at cannot be earlier than filed_at",
    ):
        Claim.model_validate(payload)


def test_claim_rejects_empty_authorized_roles() -> None:
    payload = valid_claim_data()
    payload["authorized_roles"] = []

    with pytest.raises(ValidationError):
        Claim.model_validate(payload)


def test_claim_rejects_unknown_fields() -> None:
    payload = valid_claim_data()
    payload["unexpected_field"] = "should fail"

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Claim.model_validate(payload)
