from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from schemas.common import JsonDecimal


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
    created_at: datetime
    # The CO codes this question maps to (e.g. ["CO1", "CO2"]) — a question
    # can map to more than one CO; this is never collapsed to a single value.
    co_codes: list[str] = []


class QuestionUploadResult(BaseModel):
    questions: list[QuestionRead]
    validation: dict[str, Any]


class QuestionReplaceImpact(BaseModel):
    questions: int = 0
    question_co_mappings: int = 0
    marks_uploads: int = 0
    student_marks: int = 0
    calculations: int = 0
    reports: int = 0

