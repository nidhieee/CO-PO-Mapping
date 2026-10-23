from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from schemas.common import JsonDecimal, reject_null
from services.question_numbers import outcome_sort_key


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


class OutcomeRead(BaseModel):
    """A CO, PO or PSO as returned by the review edit endpoints (T2.1)."""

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


class SchemeRowView(BaseModel):
    type: Optional[str] = None
    total_marks: Optional[JsonDecimal] = None
    scaled_marks: Optional[JsonDecimal] = None
    cards: int = 0
    is_total: bool = False
    # False for the term-end exam (TEE): no card, not in attainment (T4.1b)
    in_attainment: bool = True
    note: Optional[str] = None


class AssessmentCoMapEntry(BaseModel):
    """One row of the course policy's "Assessments and Mapping to Course
    Outcomes" table (M2.4): the component as written, the scheme row and the
    card it matched (None when it matched none), the COs it ticks."""

    component: str
    scheme_index: Optional[int] = None
    card: Optional[str] = None
    co_codes: list[str] = []
    provenance: Optional[dict[str, Any]] = None


class SchemeCardView(BaseModel):
    """A card the assessment scheme makes: a row of the review's CO grid."""

    name: str
    scheme_index: int
    type: Optional[str] = None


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
    # One entry per assessment_scheme row: how it reads as assessment cards
    # (type, total_marks, scaled_marks, cards, is_total, note). Read-only.
    assessment_scheme_rows: list[SchemeRowView] = []
    # The CO x assessment table (M2.4); None when the course policy has none
    assessment_co_map: Optional[list[AssessmentCoMapEntry]] = None
    # The cards the scheme makes, for the "COs tested by each assessment" grid
    assessment_cards: list[SchemeCardView] = []
    assessment_warning: Optional[str] = None
    academic_year_updated: Optional[str] = None
    duplicate_code_warning: Optional[str] = None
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

    @field_validator("program_outcomes", "program_specific_outcomes", mode="after")
    @classmethod
    def _by_number(cls, items: list) -> list:
        """PO1, PO2 … PO10, not the stored (extraction) order (NEW-17)."""
        return sorted(items, key=lambda o: outcome_sort_key(o.code))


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


# ── Review edits (T2.1) ─────────────────────────────────────────────────────

class AssessmentCoMapRow(BaseModel):
    component: str = Field(..., min_length=1, max_length=200)
    scheme_index: Optional[int] = Field(None, ge=0)
    card: Optional[str] = Field(None, max_length=200)
    co_codes: list[str] = Field(default_factory=list, max_length=100)


class AssessmentCoMapUpdate(BaseModel):
    """The whole CO x assessment table (M2.4): one row per component."""

    entries: list[AssessmentCoMapRow] = Field(default_factory=list, max_length=200)


class CoursePolicyUpdate(BaseModel):
    """PATCH of the policy's details: only the fields sent change; null
    clears. `academic_year` is the class's and cannot be edited here."""

    course_name: Optional[str] = Field(None, max_length=255)
    course_code: Optional[str] = Field(None, max_length=50)
    abbreviation: Optional[str] = Field(None, max_length=50)
    department: Optional[str] = Field(None, max_length=255)
    program: Optional[str] = Field(None, max_length=255)
    semester: Optional[str] = Field(None, max_length=20)
    credits: Optional[Decimal] = Field(None, ge=0, le=99)
    regulation: Optional[str] = Field(None, max_length=100)
    academic_year_from_document: Optional[str] = Field(None, max_length=20)
    academic_year: Optional[str] = Field(None, max_length=20)


class OutcomeCreate(BaseModel):
    """A new CO, PO or PSO. `code` is stored upper-case (CO1 / PO1 / PSO1)."""

    code: str = Field(..., min_length=1, max_length=20)
    description: str = Field("", max_length=5000)
    display_order: Optional[int] = Field(None, ge=0)


class OutcomeUpdate(BaseModel):
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    description: Optional[str] = Field(None, max_length=5000)
    display_order: Optional[int] = Field(None, ge=0)

    _not_null = field_validator("code", "description")(reject_null)


class MappingCellUpdate(BaseModel):
    """One CO × PO or CO × PSO cell: exactly one of po_id / pso_id;
    strength 1–3, or null to clear the cell."""

    co_id: UUID
    po_id: Optional[UUID] = None
    pso_id: Optional[UUID] = None
    strength: Optional[int] = Field(..., ge=1, le=3)

    @model_validator(mode="after")
    def _one_target(self):
        if (self.po_id is None) == (self.pso_id is None):
            raise ValueError("Give exactly one of po_id or pso_id.")
        return self


class MappingCellRead(BaseModel):
    co_id: UUID
    po_id: Optional[UUID] = None
    pso_id: Optional[UUID] = None
    # None: the cell is empty
    strength: Optional[int] = None
    id: Optional[UUID] = None


class SchemeItemCreate(BaseModel):
    """One row of the assessment scheme, as extracted: name, weightage, rules."""

    assessment_type: str = Field(..., min_length=1, max_length=255)
    type: Optional[str] = Field(None, max_length=50)
    weightage: str = Field("", max_length=255)
    rules: str = Field("", max_length=2000)
    # The group heading of the scheme table ("Class Tests", "Term-work"), M3.4
    group: str = Field("", max_length=100)


class SchemeItemUpdate(BaseModel):
    assessment_type: Optional[str] = Field(None, min_length=1, max_length=255)
    type: Optional[str] = Field(None, max_length=50)
    weightage: Optional[str] = Field(None, max_length=255)
    rules: Optional[str] = Field(None, max_length=2000)
    group: Optional[str] = Field(None, max_length=100)

    _not_null = field_validator("assessment_type")(reject_null)
