from __future__ import annotations

from typing import Generic, List, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    total: int
    items: List[T]

    model_config = {"from_attributes": True}


class ErrorResponse(BaseModel):
    error: dict  # {"code": "...", "message": "..."}

    model_config = {"from_attributes": True}


class StatusResponse(BaseModel):
    status: str
    message: str

    model_config = {"from_attributes": True}
