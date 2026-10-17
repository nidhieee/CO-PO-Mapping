from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from schemas.common import JsonDecimal


class AttainmentCalculationCreate(BaseModel):
    marks_upload_id: UUID


class QuestionAttainmentRead(BaseModel):
    """One (leaf question, CO) result (T4.1): attempted, attained and the
    question % at full precision (null when nobody attempted it)."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question_id: UUID
    question_no: Optional[str] = None
    display_order: Optional[int] = None
    co_id: UUID
    co_code: Optional[str] = None
    max_marks: JsonDecimal
    threshold_marks: JsonDecimal
    # Attempted: students with a number entered (blank and AB left out)
    valid_student_count: int
    # Attained: of those, marks >= 40% of the max
    students_above_threshold: int
    attainment_percentage: Optional[JsonDecimal] = None


class COAttainmentRead(BaseModel):
    """The assessment CO %: the average of its questions' %."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    co_id: UUID
    co_code: Optional[str] = None
    attainment_percentage: JsonDecimal


class AttainmentCalculationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    marks_upload_id: UUID
    calculation_version: str
    threshold: JsonDecimal
    status: str
    created_at: datetime
    completed_at: Optional[datetime]
    question_attainments: list[QuestionAttainmentRead] = []
    co_attainments: list[COAttainmentRead] = []


# ── Class attainment (T4.1): GET /classes/{id}/attainment ───────────────────

class ClassCOContribution(BaseModel):
    """One assessment's share of a class CO %."""
    assessment_id: UUID
    name: str
    type: Optional[str] = None
    percentage: JsonDecimal
    weight: JsonDecimal
    # "course_policy" (marks in the scheme), "max_marks" or "paper_total"
    weight_source: Optional[str] = None


class ClassCOAttainment(BaseModel):
    co_id: UUID
    code: str
    description: Optional[str] = None
    # Weighted average over the contributing assessments; null when none tests it
    percentage: Optional[JsonDecimal] = None
    assessment_count: int = 0
    contributions: list[ClassCOContribution] = []


class ClassOutcomeAttainment(BaseModel):
    """A PO or PSO: sum(strength x CO %) / sum(strength) over its mapped COs."""
    id: UUID
    code: str
    description: Optional[str] = None
    percentage: Optional[JsonDecimal] = None


class ClassAttainmentAssessment(BaseModel):
    assessment_id: UUID
    name: str
    type: Optional[str] = None
    slug: str
    generated: bool
    weight: Optional[JsonDecimal] = None
    weight_source: Optional[str] = None


class ClassAttainmentRead(BaseModel):
    class_id: UUID
    threshold: JsonDecimal
    # "Based on N of M assessments" (the TEE never counts)
    assessments_total: int
    assessments_counted: int
    assessments: list[ClassAttainmentAssessment] = []
    course_outcomes: list[ClassCOAttainment] = []
    program_outcomes: list[ClassOutcomeAttainment] = []
    program_specific_outcomes: list[ClassOutcomeAttainment] = []
