"""
Marks Parser — transforms raw extracted sheet data into a structured
internal representation with normalized question IDs, per-student marks,
and a question hierarchy.

INPUT (from marks_extractor):
    {
        "column_map": [{"col_index": 3, "raw_header": "Q1", "normalized_id": "Q1"}, ...],
        "data_rows": [[val1, val2, ...], ...],
        "header_rows_used": [0, 1],
        "data_start_row": 2,
        "is_ambiguous": False,
    }

OUTPUT:
    {
        "questions": [
            {
                "question_id": "Q1(a)",       # normalized canonical ID
                "column_name": "Q1(a)",       # original raw header label
                "marks": [4.5, 3.0, None, ...]  # per-student marks (None = missing)
            },
            ...
        ],
        "question_hierarchy": {
            "Q1": ["Q1(a)", "Q1(b)"],
            "Q2": ["Q2(a)", "Q2(b)"]
        }
    }
"""

import logging
from typing import List, Dict, Any, Optional

from modules.marks.marks_normalizer import build_question_hierarchy


logger = logging.getLogger(__name__)


def _safe_float(value: Any) -> Optional[float]:
    """
    Safely convert a cell value to float.

    Returns None if the value is missing, empty, or not a number.
    This is important because student marks cells can contain:
    - numbers (int or float)
    - empty cells (None)
    - text like "AB" (absent)
    - NaN values
    """
    if value is None:
        return None

    if isinstance(value, (int, float)):
        import math
        if math.isnan(value):
            return None
        return float(value)

    # Try string conversion
    text = str(value).strip()
    if not text or text.lower() in ('none', 'nan', 'ab', 'absent', '-', ''):
        return None

    try:
        return float(text)
    except (ValueError, TypeError):
        return None


def parse_marks(extracted_sheet: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse a single extracted sheet into the structured internal format.

    This function takes the output of extract_marks_sheet() and produces
    a list of question records with normalized IDs and per-student marks.

    PARSING LOGIC:
    1. Iterate through the column_map to get question column positions.
    2. For each question column, extract all student marks from data_rows.
    3. Build the question hierarchy from the normalized IDs.
    4. Return the structured output.

    If the extraction had an error, returns an empty structure.
    """
    # Handle error cases
    if "error" in extracted_sheet:
        logger.error("Skipping parse — extraction error: %s", extracted_sheet["error"])
        return {
            "questions": [],
            "question_hierarchy": {},
            "students": [],
        }

    column_map = extracted_sheet.get("column_map", [])
    data_rows = extracted_sheet.get("data_rows", [])

    if not column_map:
        logger.warning("No question columns found in extracted data.")
        return {
            "questions": [],
            "question_hierarchy": {},
            "students": [],
        }

    # Build question records
    questions = []

    for col_info in column_map:
        col_idx = col_info["col_index"]
        raw_header = col_info["raw_header"]
        norm_id = col_info["normalized_id"]

        # Extract marks for this column from all data rows
        marks = []
        for row in data_rows:
            if col_idx < len(row):
                marks.append(_safe_float(row[col_idx]))
            else:
                marks.append(None)

        questions.append({
            "question_id": norm_id,
            "column_name": raw_header,
            "marks": marks,
        })

    # Build question hierarchy from the normalized IDs
    question_ids = [q["question_id"] for q in questions]
    hierarchy = build_question_hierarchy(question_ids)

    # Build per-row student identity, if an identifier/name column was
    # located during extraction. `row_index` is the row's position within
    # this sheet's data rows — the same positional index used for each
    # question's `marks` list — so callers can zip a student to their
    # marks. `identifier` is None (not a fabricated value) when no
    # identifier column was found; callers must not invent one.
    identifier_col = extracted_sheet.get("identifier_col")
    name_col = extracted_sheet.get("name_col")
    students = []
    for row_idx, row in enumerate(data_rows):
        identifier = None
        if identifier_col is not None and identifier_col < len(row) and row[identifier_col] is not None:
            identifier = str(row[identifier_col]).strip() or None
        name = None
        if name_col is not None and name_col < len(row) and row[name_col] is not None:
            name = str(row[name_col]).strip() or None
        students.append({"row_index": row_idx, "identifier": identifier, "name": name})

    logger.info(
        "Parsed %d question columns across %d students. Hierarchy: %d parent questions. "
        "Identity columns: identifier=%s, name=%s.",
        len(questions),
        len(data_rows),
        len(hierarchy),
        extracted_sheet.get("identifier_header"),
        extracted_sheet.get("name_header"),
    )

    return {
        "questions": questions,
        "question_hierarchy": hierarchy,
        "students": students,
    }