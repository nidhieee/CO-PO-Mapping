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

AssessmentStatus = Literal["Pending", "Completed", "Active", "Archived"]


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
