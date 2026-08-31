"""
Marks Service — orchestrates the marks pipeline.

Pipeline: extract → parse → validate → compute averages

OUTPUT CONTRACT (PRESERVED for backward compatibility):
    {
        "status": "success",
        "filename": "marks.xlsx",
        "sheets": {
            "Sheet1": {
                "questions": [
                    {"question": "Q1(a)", "average_marks": 3.5},
                    ...
                ],
                "question_hierarchy": {...},   # additive
                "validation": {...},           # additive
                "students": [                  # additive — see marks_parser.parse_marks
                    {"row_index": 0, "identifier": "70022100431", "name": "RAVI PATEL"},
                    ...
                ]
            }
        }
    }

The "questions" list with "question" and "average_marks" keys is the exact
format consumed by attainment_service.py — this MUST NOT change.

"students" carries per-row identity (institutional ID / name), keyed by
`row_index` — the same positional index used in each `student_marks[i]`
entry's `marks` list — so a caller persisting to the database can zip a
student to their mark. `identifier` is None when no identifier column
could be located in the sheet; callers must treat that as "no reliable
student identity available," never invent a placeholder.
"""

import logging
import pandas as pd
from io import BytesIO
from typing import Dict, Any, Optional, List

from modules.marks.marks_extractor import extract_marks_sheet, get_sheet_names
from modules.marks.marks_parser import parse_marks
from modules.marks.marks_validator import validate_marks


# Configure logging for marks module
logger = logging.getLogger("marks")
logger.setLevel(logging.INFO)

# Add console handler if not already present (only validation + errors)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "[%(levelname)s] %(name)s: %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)


def _compute_average(marks: List[Optional[float]]) -> float:
    """
    Compute the average of a marks list, ignoring None values.

    Returns 0 if all values are None or the list is empty.
    """
    valid_marks = [m for m in marks if m is not None]
    if not valid_marks:
        return 0.0
    return round(sum(valid_marks) / len(valid_marks), 2)


def process_marks(content: bytes, filename: str) -> Dict[str, Any]:
    """
    Full marks processing pipeline for all sheets in a workbook.

    Steps:
    1. Get all sheet names from the workbook.
    2. For each sheet:
       a. Extract raw data with header detection (marks_extractor).
       b. Parse into structured question records (marks_parser).
       c. Validate and score (marks_validator).
       d. Compute per-question average marks.
    3. Return the combined result.

    The output shape matches the original contract consumed by
    attainment_service.py, with new metadata added alongside.
    """
    try:
        sheet_names = get_sheet_names(content)

        if not sheet_names:
            logger.error("No sheets found in '%s'.", filename)
            return {
                "status": "error",
                "message": f"No sheets found in {filename}",
            }

        output: Dict[str, Any] = {}

        for sheet_name in sheet_names:
            logger.info("Processing sheet: '%s'", sheet_name)

            try:
                # Step 1: Extract — header detection + column resolution
                extracted = extract_marks_sheet(content, sheet_name)

                if "error" in extracted and not extracted.get("column_map"):
                    logger.error("Extraction failed for sheet '%s': %s", sheet_name, extracted["error"])
                    output[sheet_name] = {
                        "questions": [],
                        "error": extracted["error"],
                    }
                    continue

                # Step 2: Parse — build structured question records
                parsed = parse_marks(extracted)

                # Step 3: Validate — check data quality + compute confidence
                is_ambiguous = extracted.get("is_ambiguous", False)
                validation = validate_marks(parsed, is_ambiguous=is_ambiguous)

                # Step 4: Compute average marks per question
                # This produces the backward-compatible output format:
                #   [{"question": "Q1(a)", "average_marks": 3.5}, ...]
                question_data = []
                for q in parsed.get("questions", []):
                    avg = _compute_average(q.get("marks", []))
                    question_data.append({
                        "question": q["question_id"],    # Normalized ID
                        "average_marks": avg,
                    })

                # Build student_marks: per-question arrays of individual student marks.
                # This is consumed by attainment_service for threshold-based attainment.
                student_marks_data = []
                for q in parsed.get("questions", []):
                    student_marks_data.append({
                        "question_id": q["question_id"],
                        "marks": q.get("marks", []),
                    })

                output[sheet_name] = {
                    "questions": question_data,                          # PRESERVED — backward compatible
                    "student_marks": student_marks_data,                 # NEW — per-student marks for attainment
                    "question_hierarchy": parsed.get("question_hierarchy", {}),  # additive
                    "validation": validation,                            # additive
                    "students": parsed.get("students", []),              # additive — per-row identity
                }

                logger.info(
                    "Sheet '%s': %d questions, validation %s (score: %d)",
                    sheet_name,
                    len(question_data),
                    "PASS" if validation.get("valid") else "FAIL",
                    validation.get("score", 0),
                )

            except Exception as sheet_error:
                logger.error("Error processing sheet '%s': %s", sheet_name, str(sheet_error))
                output[sheet_name] = {
                    "questions": [],
                    "error": str(sheet_error),
                }

        return {
            "status": "success",
            "filename": filename,
            "sheets": output,
        }

    except Exception as e:
        logger.error("Failed to process marks file '%s': %s", filename, str(e))
        return {
            "status": "error",
            "message": str(e),
        }


# ══════════════════════════════════════════════════════════════════
# EXISTING — Attainment helper functions (unchanged)
# ══════════════════════════════════════════════════════════════════

def calculate_question_attainment(
    marks_df,
    question_info
):

    result = []

    for question, info in question_info.items():

        if question not in marks_df.columns:
            continue

        avg_marks = pd.to_numeric(
            marks_df[question],
            errors="coerce"
        ).mean()

        attainment = (
            avg_marks /
            info["max_marks"]
        ) * 100

        result.append({
            "question": question,
            "co": info["co"],
            "avg_marks": round(avg_marks, 2),
            "max_marks": info["max_marks"],
            "attainment": round(attainment, 2)
        })

    return pd.DataFrame(result)


def calculate_co_attainment(
    question_attainment_df
):

    return (
        question_attainment_df
        .groupby("co")["attainment"]
        .mean()
        .reset_index()
        .rename(
            columns={
                "attainment":
                "co_attainment"
            }
        )
    )