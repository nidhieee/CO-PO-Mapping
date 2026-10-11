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

import re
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
    data_start = extracted_sheet.get("data_start_row", 0)
    identifier_col = extracted_sheet.get("identifier_col")
    name_col = extracted_sheet.get("name_col")

    if not column_map:
        logger.warning("No question columns found in extracted data.")
        return {
            "questions": [],
            "question_hierarchy": {},
            "students": [],
            "skipped_rows": [],
            "rows_with_marks_no_id": [],
            "max_marks_row": None,
        }

    students = []
    skipped_rows = []
    rows_with_marks_no_id = []
    max_marks_row = None
    imported_row_indices = []

    for row_idx, row in enumerate(data_rows):
        excel_row = data_start + row_idx + 1

        first_cell = row[0] if len(row) > 0 and row[0] is not None else ""
        id_cell = (
            row[identifier_col]
            if identifier_col is not None and identifier_col < len(row) and row[identifier_col] is not None
            else ""
        )

        # Detect "Max Marks" row (first cell or identifier cell matches /max/i)
        is_max_marks = bool(
            re.search(r'\bmax\b', str(first_cell), re.I)
            or (id_cell and re.search(r'\bmax\b', str(id_cell), re.I))
        )
        if is_max_marks:
            max_values = {}
            for col_info in column_map:
                c_idx = col_info["col_index"]
                max_values[col_info["normalized_id"]] = _safe_float(row[c_idx]) if c_idx < len(row) else None
            max_marks_row = {
                "excel_row": excel_row,
                "values": max_values,
            }
            skipped_rows.append(f"Row {excel_row} skipped: max marks")
            continue

        # Extract identifier and name (B-10: blank names stay empty, never "nan")
        identifier = None
        if identifier_col is not None and identifier_col < len(row) and row[identifier_col] is not None:
            val_str = str(row[identifier_col]).strip()
            if val_str and val_str.lower() not in ("nan", "none"):
                identifier = val_str

        name = ""
        if name_col is not None and name_col < len(row) and row[name_col] is not None:
            val_str = str(row[name_col]).strip()
            if val_str and val_str.lower() not in ("nan", "none"):
                name = val_str

        # Check if row has any marks in question columns
        row_has_marks = any(
            _safe_float(row[col_info["col_index"]]) is not None
            for col_info in column_map
            if col_info["col_index"] < len(row)
        )

        if not identifier and not row_has_marks:
            skipped_rows.append(f"Row {excel_row} skipped: no student ID")
            continue

        if not identifier and row_has_marks:
            rows_with_marks_no_id.append({
                "excel_row": excel_row,
                "row_index": row_idx,
            })
            continue

        # Valid student row
        students.append({
            "row_index": len(students),
            "data_row_index": row_idx,
            "excel_row": excel_row,
            "identifier": identifier,
            "name": name,
        })
        imported_row_indices.append(row_idx)

    # Build question records with marks for imported students only
    questions = []
    for col_info in column_map:
        col_idx = col_info["col_index"]
        raw_header = col_info["raw_header"]
        norm_id = col_info["normalized_id"]

        marks = []
        for r_idx in imported_row_indices:
            row = data_rows[r_idx]
            if col_idx < len(row):
                marks.append(_safe_float(row[col_idx]))
            else:
                marks.append(None)

        questions.append({
            "question_id": norm_id,
            "column_name": raw_header,
            "col_index": col_idx,
            "marks": marks,
        })

    # Build question hierarchy from the normalized IDs
    question_ids = [q["question_id"] for q in questions]
    hierarchy = build_question_hierarchy(question_ids)

    logger.info(
        "Parsed %d question columns across %d students (%d skipped). Hierarchy: %d parent questions. "
        "Identity columns: identifier=%s, name=%s.",
        len(questions),
        len(students),
        len(skipped_rows),
        len(hierarchy),
        extracted_sheet.get("identifier_header"),
        extracted_sheet.get("name_header"),
    )

    return {
        "questions": questions,
        "question_hierarchy": hierarchy,
        "students": students,
        "skipped_rows": skipped_rows,
        "rows_with_marks_no_id": rows_with_marks_no_id,
        "max_marks_row": max_marks_row,
    }