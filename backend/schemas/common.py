"""Shared API schema pieces."""

from decimal import Decimal
from typing import Annotated, Any, Optional
from pydantic import BaseModel, PlainSerializer

# Serializes Decimal as float in JSON responses (fixes B-07, NaN% issue),
# while preserving Python Decimal precision in arithmetic/models.
JsonDecimal = Annotated[
    Decimal, PlainSerializer(lambda v: float(v) if v is not None else None, return_type=float, when_used="json")
]


class ErrorDetail(BaseModel):
    type: str
    message: str
    field: Optional[str] = None
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
