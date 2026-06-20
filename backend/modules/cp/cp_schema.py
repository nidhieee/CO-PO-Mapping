from pydantic import BaseModel
from typing import List, Dict, Optional


class CourseOutcome(BaseModel):
    """A single Course Outcome (CO) with its identifier and description."""
    co_id: str
    description: str


class ProgramOutcome(BaseModel):
    """A single Program Outcome (PO) with its identifier and description."""
    po_id: str
    description: str


class CPOutput(BaseModel):
    """Structured output from parsing a Course Plan document."""
    course_code: str = ""
    course_name: str = ""
    course_outcomes: List[CourseOutcome] = []
    program_outcomes: List[ProgramOutcome] = []
    co_po_mapping: Dict[str, Dict[str, int]] = {}


class ValidationOutput(BaseModel):
    """Validation result for a parsed Course Plan."""
    valid: bool
    score: int
    errors: List[str] = []
