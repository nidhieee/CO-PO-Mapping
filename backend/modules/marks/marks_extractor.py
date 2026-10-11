"""
Marks Extractor — reads Excel sheets using pandas with header=None,
detects header rows dynamically, and extracts raw data.

HEADER DETECTION LOGIC:
    1. Read the sheet using pd.read_excel(header=None)
    2. Scan the first 10 rows.
    3. For each row, count cells that look like question labels (Q1) or sub-parts (a, i).
    4. Find contiguous rows that form the header block (1, 2, or 3 rows).
    5. Resolve merged cells by forward-filling the parent header rows.
"""

import re
import logging
import pandas as pd
from io import BytesIO
from typing import List, Dict, Any, Tuple, Optional

from modules.marks.marks_normalizer import (
    is_question_label,
    is_sub_part_label,
    is_identifier_label,
    is_name_label,
    merge_n_row_headers,
    _REJECT_PATTERNS,
)

logger = logging.getLogger(__name__)

_HEADER_SCAN_DEPTH = 10

def _count_question_labels(row_list: List[Any]) -> int:
    """Count how many cells look like top-level question labels (Q1, Q2, etc.)."""
    has_header_cue = any(
        pd.notna(c) and (
            is_identifier_label(str(c).strip())
            or is_name_label(str(c).strip())
            or re.match(r'^[Qq][\.\s]*\d', str(c).strip())
            or re.match(r'^\d+[\.\s\(\[]*[a-zA-Z]', str(c).strip())
        )
        for c in row_list
    )
    count = 0
    for cell in row_list:
        if pd.notna(cell):
            text = str(cell).strip()
            if has_header_cue:
                if is_question_label(text):
                    count += 1
            else:
                if (re.match(r'^[Qq][\.\s]*\d', text) or re.match(r'^\d+[\.\s\(\[]*[a-zA-Z]', text)) and is_question_label(text):
                    count += 1
    return count

def _count_sub_part_labels(row_list: List[Any]) -> int:
    """Count how many cells look like sub-part labels (a, b, c, i, ii, etc.)."""
    count = 0
    for cell in row_list:
        if pd.notna(cell) and is_sub_part_label(str(cell).strip()):
            count += 1
    return count

def _is_subpart_header_row(
    df: pd.DataFrame,
    cand_idx: int,
    id_col: Optional[int],
    q_col_indices: List[int],
) -> bool:
    """
    B-01: A row is a sub-part header only if its student-ID cell is empty
    AND at least half of the question columns hold sub-part labels (a–h, i–v).
    """
    if not q_col_indices:
        return False

    # 1. Student-ID cell must be empty
    if id_col is not None and id_col < df.shape[1]:
        val = df.iat[cand_idx, id_col]
        if pd.notna(val) and str(val).strip() != "" and str(val).strip().lower() not in ("nan", "none"):
            return False

    # 2. At least half of the question columns hold sub-part labels (a–h, i–v)
    sub_count = 0
    for col_idx in q_col_indices:
        if col_idx < df.shape[1]:
            val = df.iat[cand_idx, col_idx]
            if pd.notna(val) and is_sub_part_label(str(val).strip()):
                sub_count += 1

    return sub_count >= (len(q_col_indices) / 2) and sub_count > 0

def detect_header_rows(df: pd.DataFrame) -> Tuple[List[int], int, bool]:
    """
    Scan the first N rows to find header row(s) containing question labels.
    Handles 1, 2, or 3 contiguous header rows.
    """
    scan_depth = min(len(df), _HEADER_SCAN_DEPTH)
    if scan_depth == 0:
        return [], 0, True

    rows = df.head(scan_depth).values.tolist()
    
    q_scores = []
    sub_scores = []
    for r in rows:
        q_scores.append(_count_question_labels(r))
        sub_scores.append(_count_sub_part_labels(r))

    max_q_score = max(q_scores) if q_scores else 0
    if max_q_score == 0:
        logger.warning("No question labels detected in first %d rows.", scan_depth)
        return [0], 1, True

    primary_idx = q_scores.index(max_q_score)
    is_ambiguous = max_q_score <= 1

    # Find identifier column if present in the header area
    id_col = None
    for c in range(df.shape[1]):
        for r in range(scan_depth):
            val = df.iat[r, c]
            if pd.notna(val) and is_identifier_label(str(val).strip()):
                id_col = c
                break
        if id_col is not None:
            break

    # Determine question columns from primary row
    primary_row = df.iloc[primary_idx]
    q_col_indices = [
        c for c in range(df.shape[1])
        if pd.notna(primary_row.iat[c]) and is_question_label(str(primary_row.iat[c]).strip())
    ]
    if q_col_indices:
        first_q = min(q_col_indices)
        expanded_q_cols = []
        for c in range(first_q, df.shape[1]):
            val = primary_row.iat[c]
            val_str = str(val).strip() if pd.notna(val) else ""
            if any(p.search(val_str) for p in _REJECT_PATTERNS if val_str):
                break
            expanded_q_cols.append(c)
        if len(expanded_q_cols) >= len(q_col_indices):
            q_col_indices = expanded_q_cols

    # Check for sub-part rows immediately following the primary row (up to 2 levels deep)
    header_indices = [primary_idx]
    
    next_idx = primary_idx + 1
    if next_idx < scan_depth and _is_subpart_header_row(df, next_idx, id_col, q_col_indices):
        header_indices.append(next_idx)
        
        # Check for a third level (e.g., Roman numerals under a, b, c)
        third_idx = next_idx + 1
        if third_idx < scan_depth and _is_subpart_header_row(df, third_idx, id_col, q_col_indices):
            header_indices.append(third_idx)
            
    # Also check if the row immediately BEFORE primary was a parent
    # Sometimes primary is "a,b,c" and row before was "Q1"
    if len(header_indices) == 1:
        prev_idx = primary_idx - 1
        if prev_idx >= 0 and q_scores[prev_idx] >= 1 and _is_subpart_header_row(df, primary_idx, id_col, q_col_indices):
            header_indices = [prev_idx, primary_idx]
            is_ambiguous = False

    header_indices = sorted(list(set(header_indices)))
    data_start = header_indices[-1] + 1

    return header_indices, data_start, is_ambiguous

def _resolve_question_columns(df: pd.DataFrame, header_indices: List[int]) -> List[Dict[str, Any]]:
    """
    Resolve N-level header rows into normalized question IDs using forward-fill
    to handle merged cells natively via pandas logic.
    """
    if not header_indices:
        return []

    # Extract the header block
    header_block = df.iloc[header_indices].copy()
    
    # Forward fill along rows (axis=1) to simulate merged cells for parent rows
    # We only forward fill the parent rows, not the bottom-most child row
    for i in range(len(header_indices) - 1):
        # ffill propagates the last valid observation forward
        header_block.iloc[i] = header_block.iloc[i].ffill()

    # Convert to list of lists for the normalizer
    header_rows = header_block.values.tolist()
    
    merged_ids = merge_n_row_headers(header_rows)
    
    columns = []
    for col_idx, norm_id in enumerate(merged_ids):
        if norm_id:
            # Build raw header string
            raw_parts = []
            for r_idx in range(len(header_indices)):
                val = header_rows[r_idx][col_idx]
                if pd.notna(val) and str(val).strip():
                    raw_parts.append(str(val).strip())
            
            # Deduplicate raw parts (e.g. Q1 Q1 a -> Q1 a)
            unique_raw_parts = []
            for part in raw_parts:
                if not unique_raw_parts or unique_raw_parts[-1] != part:
                    unique_raw_parts.append(part)
                    
            raw_header = " ".join(unique_raw_parts)

            columns.append({
                "col_index": col_idx,
                "raw_header": raw_header,
                "normalized_id": norm_id,
            })
            
    return columns

def _resolve_identity_columns(df: pd.DataFrame, header_indices: List[int]) -> Dict[str, Any]:
    """
    Locate the student-identifier and student-name columns, if present, by
    scanning the same header row(s) used for question-column detection.

    These columns are already excluded from `column_map` (they match
    `_REJECT_PATTERNS` in marks_normalizer, not the question-label
    pattern) — this only *labels* which column index holds each one, so
    callers can read the per-row identity value alongside each row's
    marks. Returns col_index=None for either when no matching header cell
    is found (e.g. a sheet identifies students only by row order); callers
    must treat that as "no reliable student identity available" rather
    than inventing one.
    """
    if not header_indices:
        return {"identifier_col": None, "identifier_header": None, "name_col": None, "name_header": None}

    header_block = df.iloc[header_indices]
    identifier_col = None
    identifier_header = None
    name_col = None
    name_header = None

    num_cols = df.shape[1]
    for col_idx in range(num_cols):
        for row_idx in header_indices:
            val = df.iat[row_idx, col_idx]
            if pd.isna(val):
                continue
            text = str(val).strip()
            if identifier_col is None and is_identifier_label(text):
                identifier_col = col_idx
                identifier_header = text
            if name_col is None and is_name_label(text):
                name_col = col_idx
                name_header = text

    return {
        "identifier_col": identifier_col,
        "identifier_header": identifier_header,
        "name_col": name_col,
        "name_header": name_header,
    }


def extract_marks_sheet(content: bytes, sheet_name: str) -> Dict[str, Any]:
    try:
        df = pd.read_excel(BytesIO(content), sheet_name=sheet_name, header=None)

        if df.empty:
            logger.warning("Sheet '%s' is empty.", sheet_name)
            return {
                "column_map": [], "data_rows": [], "header_rows_used": [], "data_start_row": 0,
                "is_ambiguous": True, "total_rows": 0,
                "identifier_col": None, "identifier_header": None, "name_col": None, "name_header": None,
            }

        header_indices, data_start, is_ambiguous = detect_header_rows(df)
        column_map = _resolve_question_columns(df, header_indices)
        identity_columns = _resolve_identity_columns(df, header_indices)

        # Extract data rows, replacing NaNs with None for parser compatibility
        data_df = df.iloc[data_start:]
        # Convert NaN to None natively by using where(pd.notna(df), None)
        data_df = data_df.where(pd.notna(data_df), None)
        data_rows = data_df.values.tolist()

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
            **identity_columns,
        }

    except Exception as e:
        logger.error("Failed to extract sheet '%s': %s", sheet_name, str(e))
        return {"error": str(e), "column_map": [], "data_rows": []}

def get_sheet_names(content: bytes) -> List[str]:
    try:
        xl = pd.ExcelFile(BytesIO(content))
        return xl.sheet_names
    except Exception as e:
        logger.error("Failed to read workbook: %s", str(e))
        return []