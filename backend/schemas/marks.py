from datetime import datetime
from decimal import Decimal
from typing import Any, Optional, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from schemas.common import JsonDecimal


class MarksUploadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    document_id: Optional[UUID]
    template_version: Optional[str]
    file_hash: Optional[str]
    uploaded_at: datetime
    status: str
    validation_result: Optional[dict[str, Any]]
    student_count: int = 0


class StudentMarkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: UUID
    question_id: UUID
    # None = missing/absent. Never coerced to 0 — see student_marks table
    # docstring in models/marks.py.
    marks: Optional[JsonDecimal]


class MarksUploadResult(BaseModel):
    # None for a dry run (nothing saved); `validation` is the preview then
    marks_upload: Optional[MarksUploadRead] = None
    validation: dict[str, Any]


class MarksReplaceImpact(BaseModel):
    marks_uploads: int = 0
    student_marks: int = 0
    calculations: int = 0
    reports: int = 0


class MarksGridQuestion(BaseModel):
    id: UUID
    question_no: str
    max_marks: float


class MarksGridStudent(BaseModel):
    id: UUID
    identifier: str
    name: str
    roll_no: Optional[str] = None
    # One value per question, in `questions` order; None = blank in the
    # sheet (0 inside an answered or compulsory question, M2.3c), "AB" = absent
    marks: list[Optional[Union[float, str]]]
    # The set the student wrote (M2.5b); None on a one-set paper
    set_label: Optional[str] = None
    # The app's Final (compulsory + best k of each optional group); None
    # when it cannot be worked out (e.g. a pre-template upload)
    final: Optional[float] = None


class MarksGridSummary(BaseModel):
    students: int = 0
    questions: int = 0
    skipped_rows: int = 0
    warnings: int = 0


class MarksFinalGroup(BaseModel):
    label: str
    choose_count: int
    # Per member question, its grid column indexes
    members: list[list[int]]


class MarksFinalRule(BaseModel):
    """How Final is worked out, in grid column indexes (T3.4: recomputed live
    while marks are edited): compulsory columns + best `choose_count` members per group."""

    compulsory: list[int]
    groups: list[MarksFinalGroup] = []


class MarksGrid(BaseModel):
    """The latest marks upload as students × questions (T2.4; editable before verification, T3.4)."""

    marks_upload_id: Optional[UUID] = None
    questions: list[MarksGridQuestion] = []
    students: list[MarksGridStudent] = []
    final_rule: Optional[MarksFinalRule] = None
    summary: MarksGridSummary = MarksGridSummary()
    # The paper's set labels when it has several (M2.5b), the primary first
    sets: list[str] = []


class MarksCellEdit(BaseModel):
    """One corrected cell: a number (0..max), "AB" (absent) or null (blank)."""

    student_id: UUID
    question_id: UUID
    value: Optional[Union[float, str]] = None


class MarksStudentUpdate(BaseModel):
    roll_no: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    # The set (A / B) the student wrote, on a several-set paper (M2.5b)
    set_label: Optional[str] = Field(None, max_length=8)


class MarksStudentCreate(BaseModel):
    sap_id: str = Field(..., min_length=1, max_length=30)
    roll_no: Optional[str] = Field(None, max_length=50)
    name: str = Field("", max_length=200)
    # Required on a several-set paper (M2.5b)
    set_label: Optional[str] = Field(None, max_length=8)
