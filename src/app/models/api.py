"""Shared API response models."""

from typing import Generic, TypeVar

from pydantic import BaseModel

RecordT = TypeVar("RecordT")


class CollectionResponse(BaseModel, Generic[RecordT]):
    total_size: int
    done: bool = True
    records: list[RecordT]
