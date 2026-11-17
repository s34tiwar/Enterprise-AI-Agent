import json
from pathlib import Path

from app.models.crm import CRMCase, Claim, Customer

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CRM_DATA_DIRECTORY = PROJECT_ROOT / "data" / "crm"


def load_records(filename: str) -> list[dict[str, object]]:
    path = CRM_DATA_DIRECTORY / filename
    return json.loads(path.read_text(encoding="utf-8"))


def test_synthetic_crm_data_is_valid_and_linked() -> None:
    customers = [
        Customer.model_validate(record)
        for record in load_records("customers.json")
    ]
    claims = [
        Claim.model_validate(record)
        for record in load_records("claims.json")
    ]
    cases = [
        CRMCase.model_validate(record)
        for record in load_records("cases.json")
    ]

    assert len(customers) == 6
    assert len(claims) == 6
    assert len(cases) == 6

    customer_keys = {
        (customer.tenant_id, customer.customer_id) for customer in customers
    }
    claim_keys = {(claim.tenant_id, claim.claim_id) for claim in claims}
    case_keys = {(case.tenant_id, case.case_id) for case in cases}

    assert len(customer_keys) == len(customers)
    assert len(claim_keys) == len(claims)
    assert len(case_keys) == len(cases)
    assert {customer.tenant_id for customer in customers} == {
        "TENANT-001",
        "TENANT-002",
    }

    for claim in claims:
        assert (claim.tenant_id, claim.customer_id) in customer_keys

    for case in cases:
        assert (case.tenant_id, case.customer_id) in customer_keys
        if case.claim_id is not None:
            assert (case.tenant_id, case.claim_id) in claim_keys
