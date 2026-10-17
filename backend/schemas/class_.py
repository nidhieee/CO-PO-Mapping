from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.common import Abbreviation, reject_null


class ClassCreate(BaseModel):
    academic_year: str = Field(..., max_length=50, description="Academic year (e.g. 2025-26)")
    class_name: str = Field(..., max_length=100, description="Full name of the class offering")
    abbreviation: Abbreviation = Field(..., description="Short name (max 15 characters)")
    division: Optional[str] = Field(None, max_length=20)
    branch: Optional[str] = Field(None, max_length=100)
    # year_of_study is not accepted: it is derived from semester
    semester: Optional[str] = Field(None, max_length=20)
    strength: Optional[int] = Field(None, ge=0)
    setup_status: Optional[str] = Field("active", description="'draft' | 'active'")


class ClassUpdate(BaseModel):
    class_name: Optional[str] = Field(None, max_length=100)
    abbreviation: Optional[Abbreviation] = None
    division: Optional[str] = Field(None, max_length=20)
    branch: Optional[str] = Field(None, max_length=100)
    semester: Optional[str] = Field(None, max_length=20)
    strength: Optional[int] = Field(None, ge=0)
    setup_status: Optional[str] = None

    _not_null = field_validator("abbreviation")(reject_null)


class ClassRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    course_id: UUID
    academic_year: str
    class_name: str
    abbreviation: str
    # Readable URL segment (UX-04); unique within the parent
    slug: str
    division: Optional[str]
    branch: Optional[str]
    semester: Optional[str]
    # Derived from semester (1-2 -> 1, 3-4 -> 2, 5-6 -> 3, 7-8 -> 4)
    year_of_study: Optional[int]
    strength: Optional[int]
    student_count: Optional[int] = None
    setup_status: str = "active"
    created_at: datetime
    updated_at: datetime


class ClassReportResponse(BaseModel):
    document_id: UUID
    class_id: UUID
    generated_at: datetime
    file_name: str
    file_size: int


class ClassReportStatusResponse(BaseModel):
    class_id: UUID
    can_generate: bool
    pending_assessments: list[str] = []
    total_assessments: int = 0
    calculated_assessments: int = 0
    has_report: bool = False
    document_id: Optional[UUID] = None
    generated_at: Optional[datetime] = None
    file_size: Optional[int] = None


class CoursePolicyReplaceImpact(BaseModel):
    assessments: int = 0
    questions: int = 0
    marks_uploads: int = 0
    student_marks: int = 0
    students: int = 0
    calculations: int = 0
    reports: int = 0

