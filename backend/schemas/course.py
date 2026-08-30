from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class CourseCreate(BaseModel):
    code: str
    name: str
    abbreviation: Optional[str] = None
    department: Optional[str] = None
    program: Optional[str] = None
    credits: Optional[Decimal] = None


class CourseUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    abbreviation: Optional[str] = None
    department: Optional[str] = None
    program: Optional[str] = None
    credits: Optional[Decimal] = None


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    abbreviation: Optional[str]
    department: Optional[str]
    program: Optional[str]
    credits: Optional[Decimal]
    created_at: datetime
    updated_at: datetime
