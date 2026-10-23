from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.common import JsonDecimal, reject_null


class QuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    question_no: str
    question_text: Optional[str]
    max_marks: JsonDecimal
    section: Optional[str]
    is_compulsory: Optional[bool]
    choice_group: Optional[str]
    parent_question_id: Optional[UUID]
    display_order: Optional[int]
    # The optional group ("attempt k of n") it belongs to, if any (T2.1)
    group_id: Optional[UUID] = None
    created_at: datetime
    # The CO codes this question maps to (e.g. ["CO1", "CO2"]) — a question
    # can map to more than one CO; this is never collapsed to a single value.
    co_codes: list[str] = []
    # The same COs by id, for editing the tags (T2.1)
    co_ids: list[UUID] = []
    # Bloom's levels printed beside it, e.g. [1, 3] (M3.3); null when none
    bloom_levels: Optional[list[int]] = None


class QuestionReplaceImpact(BaseModel):
    questions: int = 0
    question_co_mappings: int = 0
    marks_uploads: int = 0
    student_marks: int = 0
    calculations: int = 0
    reports: int = 0



# ── Review edits (T2.1) ─────────────────────────────────────────────────────

class QuestionCreate(BaseModel):
    question_no: str = Field(..., min_length=1, max_length=50)
    question_text: Optional[str] = Field(None, max_length=10000)
    max_marks: Decimal = Field(..., gt=0, le=1000)
    section: Optional[str] = Field(None, max_length=100)
    parent_question_id: Optional[UUID] = None
    display_order: Optional[int] = Field(None, ge=0)


class QuestionUpdate(BaseModel):
    """Only the fields sent change. question_no and max_marks cannot be
    cleared; null parent_question_id makes it a top-level question."""

    question_no: Optional[str] = Field(None, min_length=1, max_length=50)
    question_text: Optional[str] = Field(None, max_length=10000)
    max_marks: Optional[Decimal] = Field(None, gt=0, le=1000)
    section: Optional[str] = Field(None, max_length=100)
    parent_question_id: Optional[UUID] = None
    # Bloom's levels 1-6 (M3.3); [] or null clears them
    bloom_levels: Optional[list[int]] = Field(None, max_length=6)

    _not_null = field_validator("question_no", "max_marks")(reject_null)

    @field_validator("bloom_levels")
    @classmethod
    def _levels(cls, value: Optional[list[int]]) -> Optional[list[int]]:
        if value is None:
            return None
        if any(not 1 <= level <= 6 for level in value):
            raise ValueError("Bloom's levels are numbers from 1 to 6.")
        return sorted(set(value)) or None


class QuestionMove(BaseModel):
    """The up / down arrow: swap numbers with the previous / next sibling."""

    direction: Literal["up", "down"]


class QuestionReorder(BaseModel):
    """Every question id of the paper, in the new order."""

    question_ids: list[UUID] = Field(..., min_length=1)


class QuestionCOTags(BaseModel):
    """The question's CO ids (COs of the class's course policy); [] clears."""

    co_ids: list[UUID]


class QuestionGroupCreate(BaseModel):
    # Ignored: the label is worked out from the member questions (NEW-11)
    label: Optional[str] = Field(None, max_length=100)
    choose_count: int = Field(..., ge=1)
    question_ids: list[UUID] = Field(..., min_length=2)


class QuestionGroupUpdate(BaseModel):
    # Ignored: the label is worked out from the member questions (NEW-11)
    label: Optional[str] = Field(None, max_length=100)
    choose_count: Optional[int] = Field(None, ge=1)
    question_ids: Optional[list[UUID]] = None

    _not_null = field_validator("choose_count", "question_ids")(reject_null)


class QuestionGroupSuggestion(BaseModel):
    """Top-level questions the extraction marked as one choice (T2.3b)."""

    # Worked out from the questions, like a group's (NEW-11): "Q2–Q4", "Q2, Q4"
    label: str
    # The extracted choice label, as read from the paper
    choice_group: str
    question_ids: list[UUID]
    question_nos: list[str]


class QuestionGroupRead(BaseModel):
    id: UUID
    assessment_id: UUID
    # Worked out from the member questions in number order (NEW-11)
    label: str
    # The student answers this many of the group's questions
    choose_count: int
    question_ids: list[UUID] = []
    question_nos: list[str] = []


# ── Set A / B papers (M2.5) ─────────────────────────────────────────────────

class QuestionSetSummary(BaseModel):
    label: str
    primary: bool = False
    filename: Optional[str] = None
    question_count: int = 0
    extracted_at: Optional[str] = None


class QuestionSetComparison(BaseModel):
    """One other set against the primary: structure errors, CO notes (info,
    M2.5b: each student is scored with their own set's COs) and
    one row per question number ({question_no, cells: {label: {marks,
    co_codes} | null}, structure_mismatch, co_mismatch})."""

    label: str
    primary_label: str
    errors: list[str] = []
    notes: list[str] = []
    rows: list[dict[str, Any]] = []


class QuestionSetCOTags(BaseModel):
    """One question's CO tags in a non-primary set (M2.5b): codes of the
    class's course policy COs; [] clears them."""

    question_no: str = Field(..., min_length=1, max_length=50)
    co_codes: list[str] = Field(default_factory=list, max_length=20)


class QuestionSetsRead(BaseModel):
    sets: list[QuestionSetSummary] = []
    comparisons: list[QuestionSetComparison] = []
