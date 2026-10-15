from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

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
    marks_upload: MarksUploadRead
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
    # One value per question, in `questions` order; None = blank in the sheet
    marks: list[Optional[float]]


class MarksGridSummary(BaseModel):
    students: int = 0
    questions: int = 0
    skipped_rows: int = 0
    warnings: int = 0


class MarksGrid(BaseModel):
    """The latest marks upload as students × questions, read-only (T2.4)."""

    marks_upload_id: Optional[UUID] = None
    questions: list[MarksGridQuestion] = []
    students: list[MarksGridStudent] = []
    summary: MarksGridSummary = MarksGridSummary()
