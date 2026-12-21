"""Shared API response models."""

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

RecordT = TypeVar("RecordT")


class CollectionResponse(BaseModel, Generic[RecordT]):
    total_size: int
    done: bool = True
    records: list[RecordT]


class AgentQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
