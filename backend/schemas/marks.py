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

