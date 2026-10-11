"""
Marks Validator — validates parsed marks data and computes a confidence score.

VALIDATION CHECKS:
    1. Question count > 0
    2. No duplicate question IDs
    3. All question IDs are correctly formatted (match Q<n> pattern)
    4. No empty question IDs
    5. Question columns have actual data (not all None)
    6. Student count > 0

CONFIDENCE SCORING (starts at 100):
    - Header rows ambiguous:        −10
    - Zero questions detected:      score = 0 (instant fail)
    - Duplicate question IDs:       −15 per duplicate
    - Empty question IDs:           −10 per empty
    - Malformed question labels:    −5 per label
    - Question with all-None marks: −5 per question
    - Zero students:                −20
"""

import re
import logging
from typing import Dict, Any, List


logger = logging.getLogger(__name__)

# Valid question ID pattern: optional Q followed by digits, optionally with sub-parts
_VALID_QID_PATTERN = re.compile(
    r'^(?:[Qq])?\d+'                  # optional Q + number (required)
    r'(?:\([a-h]\))?'                 # optional sub-part like (a)
    r'(?:\((?:i{1,3}|iv|v)\))?'       # optional roman sub-sub like (ii)
    r'$',
    re.IGNORECASE
)


def validate_marks(
    parsed_data: Dict[str, Any],
    is_ambiguous: bool = False,
) -> Dict[str, Any]:
    """
    Validate parsed marks data and compute a confidence score.

    Args:
        parsed_data:   Output from parse_marks() containing 'questions' and 'question_hierarchy'.
        is_ambiguous:  Whether the header detection was uncertain.

    Returns:
        {
            "valid": True/False,
            "score": 85,
            "confidence": 85,
            "errors": ["..."],
            "warnings": ["..."]
        }
    """
    score = 100
    errors: List[str] = []
    warnings: List[str] = []

    questions = parsed_data.get("questions", [])

    # ── CHECK 1: Question count ──────────────────────────────────
    if not questions:
        errors.append("No questions detected in marks sheet.")
        logger.error("Validation FAIL: No questions detected.")
        return {
            "valid": False,
            "score": 0,
            "confidence": 0,
            "errors": errors,
            "warnings": warnings,
        }

    # ── CHECK 2: Header ambiguity ────────────────────────────────
    if is_ambiguous:
        warnings.append("Header row detection was ambiguous — results may be inaccurate.")
        score -= 10
        logger.warning("Validation: Header detection was ambiguous (−10).")

    # ── CHECK 3: Duplicate question IDs ──────────────────────────
    seen_ids = set()
    duplicate_ids = set()
    for q in questions:
        qid = q.get("question_id", "")
        if qid in seen_ids:
            duplicate_ids.add(qid)
        seen_ids.add(qid)

    if duplicate_ids:
        for dup in duplicate_ids:
            errors.append(f"Duplicate question ID: {dup}")
            score -= 15
        logger.error("Validation: %d duplicate question ID(s) found.", len(duplicate_ids))

    # ── CHECK 4: Empty question IDs ──────────────────────────────
    empty_count = sum(1 for q in questions if not q.get("question_id", "").strip())
    if empty_count > 0:
        errors.append(f"{empty_count} question(s) have empty IDs.")
        score -= 10 * empty_count
        logger.error("Validation: %d empty question ID(s).", empty_count)

    # ── CHECK 5: Malformed question IDs ──────────────────────────
    malformed_count = 0
    for q in questions:
        qid = q.get("question_id", "")
        if qid and not _VALID_QID_PATTERN.match(qid):
            malformed_count += 1
            warnings.append(f"Malformed question ID: '{qid}'")

    if malformed_count > 0:
        score -= 5 * malformed_count
        logger.warning("Validation: %d malformed question ID(s).", malformed_count)

    # ── CHECK 6: Questions with no marks data ────────────────────
    empty_marks_count = 0
    for q in questions:
        marks = q.get("marks", [])
        if all(m is None for m in marks):
            empty_marks_count += 1
            warnings.append(f"Question '{q.get('question_id', '?')}' has no marks data.")

    if empty_marks_count > 0:
        score -= 5 * empty_marks_count
        logger.warning("Validation: %d question(s) with all-None marks.", empty_marks_count)

    # ── CHECK 7: Student count ───────────────────────────────────
    if questions:
        student_count = len(questions[0].get("marks", []))
        if student_count == 0:
            errors.append("No student data rows found.")
            score -= 20
            logger.error("Validation: Zero student data rows.")
        else:
            logger.info("Validation: %d students found.", student_count)

    # ── CHECK 8: Lost Hierarchy / Unresolved Merged Headers ──────
    has_subparts = any('(' in q.get("question_id", "") for q in questions)
    if not has_subparts and questions:
        if duplicate_ids:
            warnings.append("Repeated top-level questions detected without sub-parts. This suggests merged headers were not resolved correctly.")
            logger.warning("Validation: Possible unresolved merged headers (duplicates without sub-parts).")
        elif len(questions) <= 4:
            warnings.append("Only a few top-level questions detected (no sub-parts). Verify that question hierarchy wasn't lost.")
            logger.warning("Validation: Possible lost hierarchy (few questions, no sub-parts).")

    # ── CHECK 9: Negative marks ──────────────────────────────────
    for q in questions:
        for m in q.get("marks", []):
            if m is not None and m < 0:
                errors.append(f"Question '{q.get('question_id', '?')}' has invalid negative mark: {m}")
                score -= 10

    # Add any skipped row notices to warnings
    for skipped in parsed_data.get("skipped_rows", []):
        warnings.append(skipped)

    # ── Clamp score ──────────────────────────────────────────────
    score = max(score, 0)

    is_valid = len(errors) == 0

    if is_valid:
        logger.info("Validation PASS — score: %d/100", score)
    else:
        logger.error("Validation FAIL — score: %d/100, errors: %s", score, errors)

    return {
        "valid": is_valid,
        "score": score,
        "confidence": score,
        "errors": errors,
        "warnings": warnings,
    }