"""
Marks Extractor — reads Excel sheets using openpyxl for raw cell-level access,
detects header rows automatically, and resolves multi-row merged headers.

HEADER DETECTION LOGIC:
    1. Read the first 10 rows of each sheet as raw cell values.
    2. For each row, count how many cells look like question labels (Q1, Q2, etc.)
       or sub-part labels (a, b, c, i, ii).
    3. The row with the most question labels is the primary header row.
    4. If the row immediately below has sub-part labels (a, b, c) aligned under
       question labels, it's a multi-row header — merge them.
    5. Everything after the header row(s) is treated as data rows.

MULTI-ROW HEADER RESOLUTION:
    When Excel contains merged cells, openpyxl reads them as:
        Row 1: Q1, None, None, Q2, None
        Row 2: a,  b,    c,    a,  b

    The extractor propagates Q1 across the None cells, then merges
    with the child row to produce: Q1(a), Q1(b), Q1(c), Q2(a), Q2(b).
"""

import logging
from io import BytesIO
from typing import List, Dict, Optional, Tuple, Any

from openpyxl import load_workbook

from modules.marks.marks_normalizer import (
    is_question_label,
    is_sub_part_label,
    normalize_question_id,
    merge_header_cells,
)


logger = logging.getLogger(__name__)

# Maximum number of rows to scan when looking for headers
_HEADER_SCAN_DEPTH = 10


def _get_raw_rows(ws, max_rows: int = None) -> List[List[Any]]:
    """
    Read all rows from an openpyxl worksheet as lists of raw values.

    Returns a list of rows, where each row is a list of cell values.
    None values are preserved (important for merged cell detection).
    """
    rows = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if max_rows is not None and i >= max_rows:
            break
        rows.append(list(row))
    return rows


def _count_question_labels(row: List[Any]) -> int:
    """Count how many cells in a row look like question labels."""
    count = 0
    for cell in row:
        if cell is not None and is_question_label(str(cell).strip()):
            count += 1
    return count


def _count_sub_part_labels(row: List[Any]) -> int:
    """Count how many cells in a row look like sub-part labels (a, b, c, i, ii)."""
    count = 0
    for cell in row:
        if cell is not None and is_sub_part_label(str(cell).strip()):
            count += 1
    return count


def detect_header_rows(rows: List[List[Any]]) -> Tuple[List[int], int, bool]:
    """
    Scan the first N rows to find header row(s) containing question labels.

    DETECTION ALGORITHM:
    1. Score each row by the number of question-label cells it contains.
    2. Pick the row with the highest score as the primary header.
    3. Check if the next row has sub-part labels — if so, it's a
       multi-row header (merged cells pattern).
    4. Check if the row BEFORE the primary header also has question labels
       that could be a parent row for the primary header's sub-parts.

    Returns:
        (header_row_indices, data_start_row, is_ambiguous)
        - header_row_indices: list of 0-based row indices that form the header
        - data_start_row: 0-based index of the first data row
        - is_ambiguous: True if header detection was uncertain
    """
    scan_depth = min(len(rows), _HEADER_SCAN_DEPTH)

    if scan_depth == 0:
        return [], 0, True

    # Score each row by question label count
    q_scores = []
    sub_scores = []
    for i in range(scan_depth):
        q_scores.append(_count_question_labels(rows[i]))
        sub_scores.append(_count_sub_part_labels(rows[i]))

    # Find the row with the most question labels
    max_q_score = max(q_scores)

    if max_q_score == 0:
        # No question labels found in any scanned row.
        # Ambiguous — we'll have to fall back to treating row 0 or 1 as header.
        logger.warning("No question labels detected in first %d rows.", scan_depth)
        return [0], 1, True

    primary_header_idx = q_scores.index(max_q_score)
    is_ambiguous = max_q_score <= 1  # Only 1 question label found — uncertain

    # Check if the next row is a sub-part row (multi-row header)
    next_idx = primary_header_idx + 1
    if next_idx < scan_depth and sub_scores[next_idx] >= 2:
        # Multi-row header detected:
        # primary_header_idx has Q1, Q2, etc.
        # next_idx has a, b, c, etc.
        logger.info(
            "Multi-row header detected: rows %d and %d",
            primary_header_idx, next_idx
        )
        return [primary_header_idx, next_idx], next_idx + 1, is_ambiguous

    # Check if the row BEFORE primary_header could be a parent row
    # (e.g., primary has sub-parts a, b, c and previous row has Q1, Q2)
    prev_idx = primary_header_idx - 1
    if prev_idx >= 0 and q_scores[prev_idx] >= 1 and sub_scores[primary_header_idx] >= 2:
        logger.info(
            "Multi-row header detected (reversed): rows %d and %d",
            prev_idx, primary_header_idx
        )
        return [prev_idx, primary_header_idx], primary_header_idx + 1, is_ambiguous

    # Single-row header
    return [primary_header_idx], primary_header_idx + 1, is_ambiguous


def _resolve_question_columns(
    rows: List[List[Any]],
    header_indices: List[int],
) -> List[Dict[str, Any]]:
    """
    Resolve header row(s) into a list of question column descriptors.

    For single-row headers:
        Normalize each cell directly.

    For multi-row headers:
        Merge parent + child rows using merge_header_cells().

    Returns a list of dicts:
        [
            {"col_index": 3, "raw_header": "Q1(a)", "normalized_id": "Q1(a)"},
            ...
        ]
    Only includes columns that are valid question columns.
    """
    if len(header_indices) == 2:
        # Multi-row header: merge parent and child rows
        parent_row = rows[header_indices[0]]
        child_row = rows[header_indices[1]]
        merged_ids = merge_header_cells(parent_row, child_row)

        columns = []
        for col_idx, norm_id in enumerate(merged_ids):
            if norm_id:
                raw = ""
                if col_idx < len(parent_row):
                    p = str(parent_row[col_idx]).strip() if parent_row[col_idx] else ""
                    c = str(child_row[col_idx]).strip() if col_idx < len(child_row) and child_row[col_idx] else ""
                    raw = f"{p} {c}".strip() if p and c else (p or c)
                columns.append({
                    "col_index": col_idx,
                    "raw_header": raw,
                    "normalized_id": norm_id,
                })
        return columns

    elif len(header_indices) == 1:
        # Single-row header: normalize each cell
        header_row = rows[header_indices[0]]
        columns = []
        for col_idx, cell in enumerate(header_row):
            if cell is None:
                continue
            cell_str = str(cell).strip()
            if is_question_label(cell_str):
                norm_id = normalize_question_id(cell_str)
                if norm_id:
                    columns.append({
                        "col_index": col_idx,
                        "raw_header": cell_str,
                        "normalized_id": norm_id,
                    })
        return columns

    return []


def extract_marks_sheet(content: bytes, sheet_name: str) -> Dict[str, Any]:
    """
    Extract structured data from a single Excel sheet.

    This is the main entry point for the extractor. It:
    1. Loads the sheet with openpyxl (preserving merged cell info).
    2. Reads all rows as raw values.
    3. Detects header row(s) automatically.
    4. Resolves question columns (handling multi-row headers).
    5. Extracts data rows below the header.

    Returns:
        {
            "column_map": [
                {"col_index": 3, "raw_header": "Q1", "normalized_id": "Q1"},
                ...
            ],
            "data_rows": [[value1, value2, ...], ...],
            "header_rows_used": [0, 1],
            "data_start_row": 2,
            "is_ambiguous": False,
            "total_rows": 50,
        }
    """
    try:
        wb = load_workbook(BytesIO(content), data_only=True, read_only=True)

        if sheet_name not in wb.sheetnames:
            logger.error("Sheet '%s' not found in workbook.", sheet_name)
            return {"error": f"Sheet '{sheet_name}' not found", "column_map": [], "data_rows": []}

        ws = wb[sheet_name]
        all_rows = _get_raw_rows(ws)
        wb.close()

        if not all_rows:
            logger.warning("Sheet '%s' is empty.", sheet_name)
            return {"column_map": [], "data_rows": [], "header_rows_used": [], "data_start_row": 0, "is_ambiguous": True, "total_rows": 0}

        # Detect header rows
        header_indices, data_start, is_ambiguous = detect_header_rows(all_rows)

        # Resolve question columns from header(s)
        column_map = _resolve_question_columns(all_rows, header_indices)

        # Extract data rows (everything after headers)
        data_rows = all_rows[data_start:]

        logger.info(
            "Sheet '%s': %d question columns detected, %d data rows, header at row(s) %s%s",
            sheet_name,
            len(column_map),
            len(data_rows),
            header_indices,
            " (AMBIGUOUS)" if is_ambiguous else ""
        )

        return {
            "column_map": column_map,
            "data_rows": data_rows,
            "header_rows_used": header_indices,
            "data_start_row": data_start,
            "is_ambiguous": is_ambiguous,
            "total_rows": len(data_rows),
        }

    except Exception as e:
        logger.error("Failed to extract sheet '%s': %s", sheet_name, str(e))
        return {"error": str(e), "column_map": [], "data_rows": []}


def get_sheet_names(content: bytes) -> List[str]:
    """Get all sheet names from an Excel workbook."""
    try:
        wb = load_workbook(BytesIO(content), data_only=True, read_only=True)
        names = wb.sheetnames
        wb.close()
        return names
    except Exception as e:
        logger.error("Failed to read workbook: %s", str(e))
        return []