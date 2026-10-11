from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from schemas.common import JsonDecimal


class CourseCreate(BaseModel):
    code: str = Field(..., max_length=50, description="Course code (e.g. CS301)")
    name: str = Field(..., max_length=255, description="Full course name")
    abbreviation: Optional[str] = Field(None, max_length=50)
    department: Optional[str] = Field(None, max_length=100)
    program: Optional[str] = Field(None, max_length=100)
    credits: Optional[Decimal] = Field(None, ge=0)


class CourseUpdate(BaseModel):
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=255)
    abbreviation: Optional[str] = Field(None, max_length=50)
    department: Optional[str] = Field(None, max_length=100)
    program: Optional[str] = Field(None, max_length=100)
    credits: Optional[Decimal] = Field(None, ge=0)


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    abbreviation: Optional[str]
    department: Optional[str]
    program: Optional[str]
    credits: Optional[JsonDecimal]
    created_at: datetime
    updated_at: datetime
