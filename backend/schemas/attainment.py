from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from schemas.common import JsonDecimal


class AttainmentCalculationCreate(BaseModel):
    marks_upload_id: UUID


class QuestionAttainmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question_id: UUID
    co_id: UUID
    max_marks: JsonDecimal
    threshold_marks: JsonDecimal
    valid_student_count: int
    students_above_threshold: int
    attainment_percentage: JsonDecimal


class COAttainmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    co_id: UUID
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
