from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AssessmentCreate(BaseModel):
    name: str
    type: Optional[str] = "Mid-Term"
    total_marks: Optional[Decimal] = None
    date: Optional[date] = None


class AssessmentUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    total_marks: Optional[Decimal] = None
    date: Optional[date] = None
    status: Optional[str] = None


class AssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: UUID
    name: str
    type: Optional[str]
    total_marks: Optional[Decimal]
    date: Optional[date]
    status: str
    created_at: datetime
    updated_at: datetime
