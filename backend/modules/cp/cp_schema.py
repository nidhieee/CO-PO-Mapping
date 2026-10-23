from pydantic import BaseModel
from typing import Dict, List, Optional


# --------------------------
# Metadata
# --------------------------

class Metadata(BaseModel):
    course_name: str = ""
    course_abbreviation: str = ""
    course_code: str = ""
    department: str = ""
    program: str = ""
    semester: str = ""
    credits: str = ""
    academic_year: str = ""
    regulation: str = ""


# --------------------------
# Course Outcomes
# --------------------------

class CourseOutcome(BaseModel):
    id: str = ""
    description: str = ""


# --------------------------
# Program Outcomes
# --------------------------

class ProgramOutcome(BaseModel):
    id: str = ""
    description: str = ""


# --------------------------
# Program Specific Outcomes
# --------------------------

class ProgramSpecificOutcome(BaseModel):
    id: str = ""
    description: str = ""


# --------------------------
# Assessment Scheme
# --------------------------

class AssessmentItem(BaseModel):
    assessment_type: str = ""
    weightage: str = ""
    rules: str = ""
    # The group heading above it in the scheme table ("Class Tests",
    # "Term-work"); None when read by the LLM or without one (M3.4)
    group: Optional[str] = None


# --------------------------
# Complete Schema
#
# Finalized CP scope: the CP module exists only to feed the
# Question Paper module and Attainment Engine. Those consume
# Metadata, COs, POs/PSOs, and the CO-PO mapping - nothing else.
# Prerequisites, references, and course objectives were removed
# since no downstream module uses them.
# --------------------------

class CoursePolicySchema(BaseModel):

    metadata: Metadata = Metadata()

    course_outcomes: List[CourseOutcome] = []

    program_outcomes: List[ProgramOutcome] = []

    program_specific_outcomes: List[ProgramSpecificOutcome] = []

    co_po_mapping: Dict[str, Dict[str, int]] = {}

    assessment_scheme: List[AssessmentItem] = []
