from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from schemas.assessment import AssessmentRead
from schemas.common import JsonDecimal


class CourseOutcomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    description: str
    display_order: Optional[int]


class ProgramOutcomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    description: str
    display_order: Optional[int]


class ProgramSpecificOutcomeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    description: str
    display_order: Optional[int]


class COPOMappingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    co_id: UUID
    po_id: Optional[UUID]
    pso_id: Optional[UUID]
    strength: int


class CoursePolicyRead(BaseModel):
    """The persisted, normalized view of a Course Policy — fetchable
    without re-running AI extraction."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: UUID
    document_id: Optional[UUID]
    academic_year: str
    course_name: Optional[str]
    course_code: Optional[str]
    abbreviation: Optional[str]
    department: Optional[str]
    program: Optional[str]
    semester: Optional[str]
    credits: Optional[JsonDecimal]
    regulation: Optional[str]
    academic_year_from_document: Optional[str]
    assessment_scheme: Optional[list[dict[str, Any]]]
    status: str
    # Teacher sign-off (T1.2): "DRAFT" or "APPROVED"
    review_status: str = "DRAFT"
    reviewed_by: Optional[UUID] = None
    reviewed_by_name: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    version: int = 1
    is_active: bool = False
    created_at: datetime
    updated_at: datetime
    course_outcomes: list[CourseOutcomeRead] = []
    program_outcomes: list[ProgramOutcomeRead] = []
    program_specific_outcomes: list[ProgramSpecificOutcomeRead] = []
    co_po_mappings: list[COPOMappingRead] = []


class CoursePolicySummary(BaseModel):
    """Lightweight row for listing a Class's Course Policy history."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    academic_year: str
    course_name: Optional[str]
    status: str
    # Teacher sign-off (T1.2): "DRAFT" or "APPROVED"
    review_status: str = "DRAFT"
    reviewed_by: Optional[UUID] = None
    reviewed_by_name: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    version: int = 1
    is_active: bool = False
    created_at: datetime


class CoursePolicyUploadResult(BaseModel):
    course_policy: CoursePolicyRead
    validation: dict[str, Any]
    # Assessment cards created from the CP's assessment scheme (T0.12)
    created_assessments: list[AssessmentRead] = []
    assessment_warning: Optional[str] = None
