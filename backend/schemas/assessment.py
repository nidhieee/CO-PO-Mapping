from datetime import date as dt_date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

from schemas.common import JsonDecimal

AssessmentType = Literal[
    "Mid-Term",
    "Quiz",
    "Project",
    "Assignment",
    "Lab Exam",
    "Presentation",
    "Research",
    "Tutorial",
    "Practical",
    "Class Participation",
    "Final Exam",
]

AssessmentStatus = Literal["Pending", "Completed", "Active"]


class AssessmentCreate(BaseModel):
    name: str = Field(..., max_length=100)
    type: Optional[AssessmentType] = "Mid-Term"
    total_marks: Optional[Decimal] = Field(None, ge=0)
    date: Optional[dt_date] = None


class AssessmentUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    type: Optional[AssessmentType] = None
    total_marks: Optional[Decimal] = Field(None, ge=0)
    date: Optional[dt_date] = None
    status: Optional[AssessmentStatus] = None
    # Marks-only assessments: the COs it tests ("COs tested", T4.1)
    co_ids: Optional[list[UUID]] = None


class AssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: UUID
    name: str
    type: Optional[str]
    total_marks: Optional[JsonDecimal]
    date: Optional[dt_date]
    status: str
    created_at: datetime
    updated_at: datetime
    # Readable URL segment (UX-04); unique within the parent
    slug: str
    # "course_policy" when the card was created from the CP's assessment
    # scheme (T0.12), otherwise "manual".
    source: str = "manual"
    # Set when the scheme scales the component (e.g. TEE 100 -> 50);
    # total_marks stays the raw maximum.
    scaled_marks: Optional[JsonDecimal] = None
    source_note: Optional[str] = None
    # Teacher sign-off on the question paper (T1.2): "DRAFT" or "APPROVED"
    qp_review_status: str = "DRAFT"
    qp_reviewed_by: Optional[UUID] = None
    qp_reviewed_by_name: Optional[str] = None
    qp_reviewed_at: Optional[datetime] = None
    # Teacher sign-off on the marks (T2.4)
    marks_review_status: str = "DRAFT"
    marks_reviewed_by: Optional[UUID] = None
    marks_reviewed_by_name: Optional[str] = None
    marks_reviewed_at: Optional[datetime] = None
    # Set when the question paper is entered by hand (T2.5)
    qp_manual_started_at: Optional[datetime] = None
    # Marks-only assessments: the COs it tests, chosen on the card (T4.1);
    # needed before Generate. Empty for a question-paper assessment.
    co_ids: list[UUID] = []
    co_codes: list[str] = []
    # No-paper cards: where co_codes come from — "table" (the course policy's
    # assessment–CO table), "all" (no row: every CO) or "card" (set on the card)
    co_source: Optional[str] = None
    # Distinct students with uploaded marks (T4.2)
    student_count: int = 0
    # Average of calculated CO %; None / null before Generate (T4.2)
    co_percentage: Optional[JsonDecimal] = None


class AssessmentsFromCoursePolicyResult(BaseModel):
    created: list[AssessmentRead] = []
    skipped_existing: list[str] = []
    warning: Optional[str] = None
