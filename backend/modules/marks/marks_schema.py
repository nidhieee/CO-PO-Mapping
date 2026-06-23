"""
Marks Schema — data structures for the marks module.

Contains both the new internal representations (QuestionColumn, ParsedMarksSheet)
and the existing attainment-related dataclasses (QuestionAttainment, COAttainment).
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional


# ══════════════════════════════════════════════════════════════════
# NEW — Internal representation for parsed marks data
# ══════════════════════════════════════════════════════════════════

@dataclass
class QuestionColumn:
    """A single question column extracted from a marks sheet."""
    question_id: str          # Normalized ID, e.g. "Q1(a)"
    column_name: str          # Original raw header label
    marks: List[Optional[float]] = field(default_factory=list)  # Per-student marks


@dataclass
class ParsedMarksSheet:
    """Complete parsed output for a single marks sheet."""
    questions: List[QuestionColumn] = field(default_factory=list)
    question_hierarchy: Dict[str, List[str]] = field(default_factory=dict)


# ══════════════════════════════════════════════════════════════════
# EXISTING — Attainment-related dataclasses (unchanged)
# ══════════════════════════════════════════════════════════════════

@dataclass
class QuestionAttainment:

    question: str
    co: str
    avg_marks: float
    max_marks: float
    attainment: float


@dataclass
class COAttainment:

    co: str
    attainment: float