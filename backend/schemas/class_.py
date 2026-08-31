from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ClassCreate(BaseModel):
    academic_year: str
    class_name: str
    division: Optional[str] = None
    branch: Optional[str] = None
    semester: Optional[str] = None
    year_of_study: Optional[int] = None
    strength: Optional[int] = None


class ClassUpdate(BaseModel):
    class_name: Optional[str] = None
    division: Optional[str] = None
    branch: Optional[str] = None
    semester: Optional[str] = None
    year_of_study: Optional[int] = None
    strength: Optional[int] = None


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
