"""
Marks Normalizer — pure utility functions for question ID normalization
and hierarchy building.

This module handles the core challenge of university marks sheets:
different faculties use wildly different column naming conventions.

Supported formats:
    Q1, Q2, Q3                         → Q1, Q2, Q3
    Q1(a), Q1(b), Q2(a)                → Q1(a), Q1(b), Q2(a)
    Q1(a)(i), Q1(a)(ii)                → Q1(a)(i), Q1(a)(ii)
    Q 1 a, Q 1 b                       → Q1(a), Q1(b)
    q1A, q2B                           → Q1(a), Q2(b)
    Merged headers: Q1|Q1|Q2 + a|b|a   → Q1(a), Q1(b), Q2(a)

Rejected labels (NOT questions):
    CO-1, CO1, PO1, PSO1, Roll No, Name, Total, etc.
"""

import re
from typing import List, Dict, Optional, Tuple


# ══════════════════════════════════════════════════════════════════
# REGEX PATTERNS
# ══════════════════════════════════════════════════════════════════

# Matches a question label like Q1, Q2, Q10, Q 1, q1
# Captures the question number
_Q_PATTERN = re.compile(
    r'^[Qq]\s*(\d+)$'
)

# Matches a full question ID like Q1(a), Q1(a)(i), Q2(b)(ii)
# with optional spaces and various separator styles
_FULL_Q_PATTERN = re.compile(
    r'^[Qq]\s*(\d+)'                          # Q + number
    r'(?:\s*[\(\.]?\s*([a-hA-H])\s*\)?\s*)?'  # optional sub-part (a-h)
    r'(?:\s*[\(\.]?\s*(i{1,3}|iv|v)\s*\)?\s*)?'  # optional sub-sub-part (roman)
    r'$'
)

# Labels that should NEVER be treated as question columns
_REJECT_PATTERNS = [
    re.compile(r'^CO[-\s]*\d', re.IGNORECASE),      # CO-1, CO1, CO 1
    re.compile(r'^PO[-\s]*\d', re.IGNORECASE),       # PO1, PO-1
    re.compile(r'^PSO[-\s]*\d', re.IGNORECASE),      # PSO1
    re.compile(r'^BL[-\s]*\d', re.IGNORECASE),       # BL-1 (Bloom's level)
    re.compile(r'^(Roll|Reg|Enroll)', re.IGNORECASE), # Roll No, Reg No
    re.compile(r'^(Name|Student)', re.IGNORECASE),    # Name, Student Name
    re.compile(r'^(Total|Sum|Grand)', re.IGNORECASE), # Total, Sum
    re.compile(r'^(Avg|Average|Mean)', re.IGNORECASE), # Average
    re.compile(r'^(Max|Min|Marks)', re.IGNORECASE),   # Max, Min
    re.compile(r'^(S\.?\s*No|Sr|Sl)', re.IGNORECASE), # S.No, Sr No
    re.compile(r'^(Att|Attend)', re.IGNORECASE),      # Attendance
    re.compile(r'^(Grade|Result)', re.IGNORECASE),    # Grade
    re.compile(r'^(Remark|Comment)', re.IGNORECASE),  # Remarks
    re.compile(r'^Unnamed', re.IGNORECASE),           # Pandas unnamed cols
]

# Matches a standalone sub-part label (used in multi-row headers)
# e.g., "a", "b", "c", "i", "ii", "iii", "iv", "v"
_SUB_PART_PATTERN = re.compile(
    r'^([a-hA-H])$'
)
_ROMAN_PART_PATTERN = re.compile(
    r'^(i{1,3}|iv|v)$',
    re.IGNORECASE
)

# Header labels that identify the student-identifier column (institutional
# ID: roll number, SAP ID, enrollment number, etc.) and the student-name
# column, respectively. Both patterns are already excluded from
# `_REJECT_PATTERNS` matching as question columns; these are additive,
# narrower patterns used only to locate and label those specific columns
# so their per-row values can be carried through as student identity
# (needed for database persistence — see marks_extractor.extract_marks_sheet
# and marks_parser.parse_marks).
_IDENTIFIER_LABEL_PATTERN = re.compile(
    r'(SAP\s*ID|Roll[\s.]*(No|Number)?|Reg(istration)?[\s.]*(No|Number)?|'
    r'Enroll(ment)?[\s.]*(No|Number)?|Student[\s.]*ID|^ID$)',
    re.IGNORECASE,
)
_NAME_LABEL_PATTERN = re.compile(
    r'(Student[\s.]*Name|^Name$)',
    re.IGNORECASE,
)


def is_identifier_label(text: str) -> bool:
    """True for header cells that name the student-identifier column
    (e.g. "SAP ID", "Roll No", "Enrollment Number")."""
    if text is None:
        return False
    text = str(text).strip()
    return bool(text) and bool(_IDENTIFIER_LABEL_PATTERN.search(text))


def is_name_label(text: str) -> bool:
    """True for header cells that name the student-name column
    (e.g. "Name", "Student Name")."""
    if text is None:
        return False
    text = str(text).strip()
    return bool(text) and bool(_NAME_LABEL_PATTERN.search(text))


# ══════════════════════════════════════════════════════════════════
# QUESTION LABEL DETECTION
# ══════════════════════════════════════════════════════════════════

def is_question_label(text: str) -> bool:
    """
    Determine if a cell value looks like a question label.

    Returns True for: Q1, Q2, Q1(a), Q1(a)(i), q 1, etc.
    Returns False for: CO-1, PO1, Roll No, Total, Name, empty, numeric, etc.

    The detection logic:
    1. Reject None, empty, or purely numeric values.
    2. Reject known non-question patterns (CO, PO, Roll No, etc.).
    3. Accept if it matches the question pattern (starts with Q + digit).
    """
    if text is None:
        return False

    text = str(text).strip()

    if not text or text.lower() == 'none':
        return False

    # Reject purely numeric values
    try:
        float(text)
        return False
    except (ValueError, TypeError):
        pass

    # Reject known non-question labels
    for pattern in _REJECT_PATTERNS:
        if pattern.search(text):
            return False

    # Accept if it starts with Q/q followed by a digit
    if re.match(r'^[Qq]\s*\d', text):
        return True

    return False


def is_sub_part_label(text: str) -> bool:
    """
    Check if text is a standalone sub-part label (a, b, c, or i, ii, iii).

    These appear in the second row of multi-row headers.
    Example: Row 1 has "Q1", Row 2 has "a", "b", "c".
    """
    if text is None:
        return False

    text = str(text).strip()
    if not text:
        return False

    return bool(_SUB_PART_PATTERN.match(text) or _ROMAN_PART_PATTERN.match(text))


# ══════════════════════════════════════════════════════════════════
# QUESTION ID NORMALIZATION
# ══════════════════════════════════════════════════════════════════

def normalize_question_id(raw: str) -> Optional[str]:
    """
    Normalize a raw question label into the canonical format: Q<n>, Q<n>(<sub>), or Q<n>(<sub>)(<roman>).

    Normalization rules:
    - Uppercase Q prefix
    - Remove all spaces
    - Wrap sub-parts in parentheses if not already wrapped
    - Lowercase sub-parts (a, b, c, i, ii, etc.)

    Examples:
        "Q1"           → "Q1"
        "Q 1"          → "Q1"
        "Q1 a"         → "Q1(a)"
        "Q1(a)"        → "Q1(a)"
        "Q 1 (a) (i)"  → "Q1(a)(i)"
        "q1A"          → "Q1(a)"
        "Q1.a"         → "Q1(a)"
        "Q1a"          → "Q1(a)"

    Returns None if the input doesn't look like a question label.
    """
    if raw is None:
        return None

    raw = str(raw).strip()
    if not raw:
        return None

    # Try matching the full pattern first (covers most cases)
    match = _FULL_Q_PATTERN.match(raw)
    if match:
        q_num = match.group(1)
        sub = match.group(2)
        subsub = match.group(3)

        result = f"Q{q_num}"
        if sub:
            result += f"({sub.lower()})"
        if subsub:
            result += f"({subsub.lower()})"
        return result

    # Try a more flexible parse: strip Q, then parse remaining parts
    # This handles cases like "Q1a", "Q1ai", "Q1(a)i"
    flexible_match = re.match(
        r'^[Qq]\s*(\d+)\s*'             # Q + number
        r'[\(\.\s]*([a-hA-H])[\)\.\s]*'  # sub-part
        r'[\(\.\s]*(i{1,3}|iv|v)?[\)\.\s]*'  # optional roman
        r'$',
        raw
    )
    if flexible_match:
        q_num = flexible_match.group(1)
        sub = flexible_match.group(2)
        subsub = flexible_match.group(3)

        result = f"Q{q_num}"
        if sub:
            result += f"({sub.lower()})"
        if subsub:
            result += f"({subsub.lower()})"
        return result

    # Last resort: if it starts with Q + digit, just normalize the Q part
    simple_match = re.match(r'^[Qq]\s*(\d+)\s*$', raw)
    if simple_match:
        return f"Q{simple_match.group(1)}"

    return None


# ══════════════════════════════════════════════════════════════════
# MULTI-ROW HEADER MERGING
# ══════════════════════════════════════════════════════════════════

def merge_header_cells(parent_row: List[Optional[str]], child_row: List[Optional[str]]) -> List[str]:
    """
    Merge two header rows into normalized question IDs.

    This handles Format D/E where Excel has merged cells:
        Row 1 (parent): Q1  |     |     | Q2  |
        Row 2 (child):  a   | b   | c   | a   |

    Merged cells in Excel cause the parent row to have the value in the
    first cell and None/empty in subsequent merged cells. We propagate
    the parent label forward across empty cells.

    Algorithm:
    1. Walk through parent_row left to right.
    2. Track the "current parent" — when we see a Q-label, that becomes
       the current parent. Empty cells inherit the previous parent.
    3. For each position, combine the current parent with the child cell.

    Returns a list of normalized question IDs (one per column).
    Empty strings indicate non-question columns.
    """
    result = []
    current_parent = None
    max_len = max(len(parent_row), len(child_row))

    for i in range(max_len):
        parent_val = str(parent_row[i]).strip() if i < len(parent_row) and parent_row[i] is not None else ""
        child_val = str(child_row[i]).strip() if i < len(child_row) and child_row[i] is not None else ""

        # Update current parent if this cell has a question label
        if parent_val and is_question_label(parent_val):
            current_parent = normalize_question_id(parent_val)

        if current_parent and child_val:
            # Child is a sub-part label (a, b, c)
            if is_sub_part_label(child_val):
                combined = f"{current_parent}({child_val.lower()})"
                result.append(combined)
            # Child is itself a question label (nested)
            elif is_question_label(child_val):
                result.append(normalize_question_id(child_val) or "")
            else:
                # Child is something else (maybe a number or text)
                result.append("")
        elif current_parent and not child_val:
            # Parent exists but no child — use parent as-is
            # (but only if there's no child row data expected)
            result.append(current_parent if parent_val else "")
        elif not current_parent and child_val and is_question_label(child_val):
            # No parent but child is a question label
            result.append(normalize_question_id(child_val) or "")
        else:
            result.append("")

    return result


# ══════════════════════════════════════════════════════════════════
# QUESTION HIERARCHY BUILDER
# ══════════════════════════════════════════════════════════════════

def merge_n_row_headers(header_rows: List[List[Optional[str]]]) -> List[str]:
    """
    Merge N header rows (1, 2, or 3) into normalized question IDs.
    Expects parent rows to already be forward-filled for merged cells.
    
    Example input (forward-filled):
      Row 1: ["Q1", "Q1", "Q1", "Q2"]
      Row 2: ["a",  "b",  "c",  "a"]
      Row 3: ["i",  None, None, None]
      
    Output: ["Q1(a)(i)", "Q1(b)", "Q1(c)", "Q2(a)"]
    """
    if not header_rows:
        return []

    num_cols = len(header_rows[0])
    num_rows = len(header_rows)
    result = []

    for c in range(num_cols):
        parts = []
        for r in range(num_rows):
            val = header_rows[r][c]
            val_str = str(val).strip() if val is not None and str(val).lower() != 'nan' else ""
            if val_str:
                parts.append(val_str)
                
        # Now we have a list of non-empty parts for this column: e.g., ["Q1", "a", "i"]
        if not parts:
            result.append("")
            continue
            
        # Is the very first part a valid question label?
        if not is_question_label(parts[0]):
            # Sometimes a sub-part is here without a parent if forward fill failed
            # Try joining all and seeing if it matches flexible
            joined = " ".join(parts)
            if is_question_label(joined):
                norm = normalize_question_id(joined)
                result.append(norm or "")
            else:
                result.append("")
            continue

        # Start with the normalized parent
        norm_parent = normalize_question_id(parts[0])
        if not norm_parent:
            result.append("")
            continue

        # Append sub-parts if they exist
        combined = norm_parent
        for part in parts[1:]:
            if is_sub_part_label(part):
                combined += f"({part.lower()})"
            elif is_question_label(part):
                # e.g., parts is ["Q1", "Q1(a)"]
                sub_norm = normalize_question_id(part)
                if sub_norm and sub_norm != combined:
                    combined = sub_norm
        
        result.append(combined)

    return result

def build_question_hierarchy(question_ids: List[str]) -> Dict[str, List[str]]:
    """
    Build a hierarchy of questions from a flat list of normalized question IDs.

    Groups sub-questions under their parent question number.

    Example:
        Input:  ["Q1(a)", "Q1(b)", "Q2(a)", "Q2(b)(i)", "Q2(b)(ii)", "Q3"]
        Output: {
            "Q1": ["Q1(a)", "Q1(b)"],
            "Q2": ["Q2(a)", "Q2(b)(i)", "Q2(b)(ii)"],
            "Q3": ["Q3"]
        }

    If a question has no sub-parts (e.g., Q3), it maps to itself in the list.
    """
    hierarchy: Dict[str, List[str]] = {}

    for qid in question_ids:
        if not qid:
            continue

        # Extract the parent question number (e.g., "Q1" from "Q1(a)(i)")
        parent_match = re.match(r'^(Q\d+)', qid)
        if parent_match:
            parent = parent_match.group(1)
            if parent not in hierarchy:
                hierarchy[parent] = []
            # Avoid duplicates
            if qid not in hierarchy[parent]:
                hierarchy[parent].append(qid)

    return hierarchy
