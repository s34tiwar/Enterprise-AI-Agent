"""JSON-backed repository for the mock CRM service."""

import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from app.models.crm import CRMCase, Claim, Customer, UserRole

ModelT = TypeVar("ModelT", bound=BaseModel)
RecordT = TypeVar("RecordT", Customer, Claim, CRMCase)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIRECTORY = PROJECT_ROOT / "data" / "crm"


class CRMRepository:
    def __init__(self, data_directory: Path = DEFAULT_DATA_DIRECTORY) -> None:
        self._data_directory = data_directory
        self._customers = tuple(self._load_records("customers.json", Customer))
        self._claims = tuple(self._load_records("claims.json", Claim))
        self._cases = tuple(self._load_records("cases.json", CRMCase))

    def _load_records(
        self,
        filename: str,
        model_type: type[ModelT],
    ) -> list[ModelT]:
        path = self._data_directory / filename
        raw_records = json.loads(path.read_text(encoding="utf-8"))
        return [model_type.model_validate(record) for record in raw_records]

    @staticmethod
    def _visible_records(
        records: tuple[RecordT, ...],
        tenant_id: str,
        role: UserRole,
    ) -> list[RecordT]:
        return [
            record
            for record in records
            if record.tenant_id == tenant_id and role in record.authorized_roles
        ]

    def list_customers(self, tenant_id: str, role: UserRole) -> list[Customer]:
        return self._visible_records(self._customers, tenant_id, role)

    def get_customer(
        self,
        customer_id: str,
        tenant_id: str,
        role: UserRole,
    ) -> Customer | None:
        return next(
            (
                customer
                for customer in self.list_customers(tenant_id, role)
                if customer.customer_id == customer_id
            ),
            None,
        )

    def list_claims(self, tenant_id: str, role: UserRole) -> list[Claim]:
        return self._visible_records(self._claims, tenant_id, role)

    def get_claim(
        self,
        claim_id: str,
        tenant_id: str,
        role: UserRole,
    ) -> Claim | None:
        return next(
            (
                claim
                for claim in self.list_claims(tenant_id, role)
                if claim.claim_id == claim_id
            ),
            None,
        )

    def list_cases(self, tenant_id: str, role: UserRole) -> list[CRMCase]:
        return self._visible_records(self._cases, tenant_id, role)

    def get_case(
        self,
        case_id: str,
        tenant_id: str,
        role: UserRole,
    ) -> CRMCase | None:
        return next(
            (
                case
                for case in self.list_cases(tenant_id, role)
                if case.case_id == case_id
            ),
            None,
        )
