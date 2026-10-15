"""Shared API schema pieces."""

from decimal import Decimal
from typing import Annotated, Any, Literal, Optional
from pydantic import BaseModel, PlainSerializer, StringConstraints

# Serializes Decimal as float in JSON responses (fixes B-07, NaN% issue),
# while preserving Python Decimal precision in arithmetic/models.
JsonDecimal = Annotated[
    Decimal, PlainSerializer(lambda v: float(v) if v is not None else None, return_type=float, when_used="json")
]


# Courses and classes have a full name and a short abbreviation; DisplayName
# says which of the two the UI shows on cards, titles and breadcrumbs.
ABBREVIATION_MAX_LENGTH = 15
Abbreviation = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ABBREVIATION_MAX_LENGTH)
]
DisplayName = Literal["full", "abbreviation"]


def reject_null(value):
    """For PATCH fields that may be omitted but can never be cleared."""
    if value is None:
        raise ValueError("This field cannot be null.")
    return value


class ErrorDetail(BaseModel):
    type: str
    message: str
    field: Optional[str] = None
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class DeleteImpact(BaseModel):
    """Counts of everything a cascading delete will remove (T0.14)."""

    classes: int = 0
    course_policies: int = 0
    assessments: int = 0
    students: int = 0
    questions: int = 0
    marks_uploads: int = 0
    student_marks: int = 0
    calculations: int = 0
    reports: int = 0


class DashboardStats(BaseModel):
    total_courses: int = 0
    total_classes: int = 0
    total_students: int = 0
    total_assessments: int = 0


class ValidationIssue(BaseModel):
    """One finding of a Course Policy / Question Paper check (T2.1)."""

    code: str
    message: str
    # {"kind", "id", "label"} of the row it is about, or None
    ref: Optional[dict[str, Any]] = None


class ValidationReport(BaseModel):
    """`errors` block verifying; `warnings` never do."""

    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []


class UnlockImpact(BaseModel):
    """What an admin unlock deletes (T2.4, DEC-71): the attainment
    calculations and reports built on the verified data."""

    calculations: int = 0
    reports: int = 0
