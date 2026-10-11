from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClassCreate(BaseModel):
    academic_year: str = Field(..., max_length=50, description="Academic year (e.g. 2025-26)")
    class_name: str = Field(..., max_length=100, description="Name of the class offering")
    division: Optional[str] = Field(None, max_length=20)
    branch: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=20)
    year_of_study: Optional[int] = Field(None, ge=1, le=10)
    strength: Optional[int] = Field(None, ge=0)


class ClassUpdate(BaseModel):
    class_name: Optional[str] = Field(None, max_length=100)
    division: Optional[str] = Field(None, max_length=20)
    branch: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=20)
    year_of_study: Optional[int] = Field(None, ge=1, le=10)
    strength: Optional[int] = Field(None, ge=0)


class ClassRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    academic_year: str
    class_name: str
    division: Optional[str]
    branch: Optional[str]
    semester: Optional[str]
    year_of_study: Optional[int]
    strength: Optional[int]
    created_at: datetime
    updated_at: datetime
