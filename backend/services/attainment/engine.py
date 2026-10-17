"""Attainment engine pure math functions.

Re-exports pure math engine from backend.modules.attainment.engine.
Documented input/output for Manav to easily inspect or adapt formulas.
"""

from backend.modules.attainment.engine import (
    ENGINE_VERSION,
    ATTAINMENT_THRESHOLD,
    HUNDRED,
    EngineQuestion,
    QuestionResult,
    Contribution,
    calculate_question,
    calculate_assessment_cos,
    calculate_class_cos,
    calculate_program_outcomes,
)

__all__ = [
    "ENGINE_VERSION",
    "ATTAINMENT_THRESHOLD",
    "HUNDRED",
    "EngineQuestion",
    "QuestionResult",
    "Contribution",
    "calculate_question",
    "calculate_assessment_cos",
    "calculate_class_cos",
    "calculate_program_outcomes",
]
