from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.common import Abbreviation, DisplayName, JsonDecimal, reject_null


class CourseCreate(BaseModel):
    code: str = Field(..., max_length=50, description="Course code (e.g. CS301)")
    name: str = Field(..., max_length=255, description="Full course name")
    abbreviation: Abbreviation = Field(..., description="Short name (max 15 characters)")
    display_name: DisplayName = Field("full", description="Which name the UI shows: 'full' | 'abbreviation'")
    department: Optional[str] = Field(None, max_length=100)
    credits: Optional[Decimal] = Field(None, ge=0)


class CourseUpdate(BaseModel):
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=255)
    abbreviation: Optional[Abbreviation] = None
    display_name: Optional[DisplayName] = None
    department: Optional[str] = Field(None, max_length=100)
    credits: Optional[Decimal] = Field(None, ge=0)

    _not_null = field_validator("abbreviation", "display_name")(reject_null)


class CourseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    abbreviation: str
    display_name: str = "full"
    department: Optional[str]
    # Readable URL segment (UX-04); unique within the parent
    slug: str
    credits: Optional[JsonDecimal]
    created_at: datetime
    updated_at: datetime
    # Counted from the database on every read (T0.14). Active classes only;
    # draft classes ("Setup incomplete") are counted separately.
    class_count: int = 0
    draft_class_count: int = 0
    student_count: int = 0
