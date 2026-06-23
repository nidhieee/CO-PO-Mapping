"""
Attainment Service — orchestrates the full CP + QP + Marks pipeline.

Calls existing module services, computes CO attainment, and generates
the Excel report workbook.
"""

import pandas as pd
from io import BytesIO

from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks
from modules.report.report_generator import generate_report


def _compute_co_attainment(qp_parsed: dict, marks_result: dict) -> list:
    """
    Compute CO-level attainment by cross-referencing:
      - QP questions (each has question_no, marks, co)
      - Marks averages (each sheet has question -> average_marks)

    For each CO:
        attainment = (sum of student avg marks for that CO's questions)
                   / (sum of max marks for that CO's questions) × 100

    Returns:
        [{"co": "CO1", "attainment_pct": 72.5}, ...]
    """
    # Build a lookup: question_no -> {max_marks, co}
    questions = qp_parsed.get("questions", [])
    if not questions:
        return []

    q_info = {}
    for q in questions:
        q_no = q.get("question_no", "")
        q_info[q_no] = {
            "max_marks": q.get("marks", 0) or 0,
            "co": q.get("co", ""),
        }

    # Gather average marks per question from marks_result.
    # marks_result structure:
    #   { "status": "success", "sheets": { "Sheet1": { "questions": [{"question": "Q1(a)", "average_marks": 3.5}, ...] } } }
    q_avg = {}
    sheets = marks_result.get("sheets", {})
    for sheet_name, sheet_data in sheets.items():
        if isinstance(sheet_data, dict) and "questions" in sheet_data:
            for q_entry in sheet_data["questions"]:
                q_name = q_entry.get("question", "")
                avg = q_entry.get("average_marks", 0)
                q_avg[q_name] = avg

    # Cross-reference: accumulate per CO
    co_totals = {}  # co -> {"sum_avg": float, "sum_max": float}

    for q_no, info in q_info.items():
        co = info["co"]
        max_marks = info["max_marks"]
        if not co or max_marks <= 0:
            continue

        # The question column names in the marks Excel might not exactly match
        # the QP question_no format, so we try a few matching strategies.
        avg, matched_col = _find_matching_avg_with_col(q_no, q_avg)

        if avg is not None:
            if co not in co_totals:
                co_totals[co] = {"sum_avg": 0.0, "sum_max": 0.0, "questions": []}
            co_totals[co]["sum_avg"] += avg
            co_totals[co]["sum_max"] += max_marks
            co_totals[co]["questions"].append(matched_col)

    # Compute attainment per CO
    import re
    result = []
    for co, totals in co_totals.items():
        if totals["sum_max"] > 0:
            pct = round((totals["sum_avg"] / totals["sum_max"]) * 100, 2)
        else:
            pct = 0.0
        result.append({
            "co": co, 
            "attainment_pct": pct, 
            "sum_max": totals["sum_max"],
            "matched_cols": totals["questions"]
        })

    # Sort by CO number
    def co_sort_key(entry):
        m = re.search(r'\d+', entry["co"])
        return int(m.group()) if m else 0

    result.sort(key=co_sort_key)
    return result


def _find_matching_avg_with_col(q_no: str, q_avg: dict):
    """
    Try to match a QP question_no (e.g. 'Q1(a)') to the marks column names.
    Returns (avg_value, matched_col_name).

    Strategies:
      1. Exact match
      2. Case-insensitive match
      3. Normalized match — strip spaces and parentheses variations
    """
    # Strategy 1: Exact match
    if q_no in q_avg:
        return q_avg[q_no], q_no

    # Strategy 2: Case-insensitive
    q_no_lower = q_no.lower().strip()
    for col, avg in q_avg.items():
        if col.lower().strip() == q_no_lower:
            return avg, col

    # Strategy 3: Normalize — remove spaces, make parens consistent
    import re
    def normalize(s):
        s = s.strip().lower()
        s = re.sub(r'\s+', '', s)
        return s

    q_norm = normalize(q_no)
    for col, avg in q_avg.items():
        if normalize(col) == q_norm:
            return avg, col

    return None, None


def run_attainment(
    cp_content: bytes,
    cp_filename: str,
    qp_content: bytes,
    qp_filename: str,
    marks_content: bytes,
    marks_filename: str,
) -> dict:
    """
    Full attainment pipeline:
      1. Process CP → parsed data + validation
      2. Process QP → parsed data + validation
      3. Process Marks → sheet averages
      4. Compute CO attainment
      5. Generate Excel report

    Returns:
        {
            "cp_validation": {"valid": bool, "score": int, "errors": [...]},
            "qp_validation": {"valid": bool, "score": int, "errors": [...]},
            "marks_validation": {"status": "success"|"error", ...},
            "co_attainment": [{"co": "CO1", "attainment_pct": 72.5}, ...],
            "report_bytes": bytes
        }
    """
    # Step 1 — CP
    cp_result = process_cp(cp_content, cp_filename)
    cp_parsed = cp_result.get("parsed_data", {})
    cp_validation = cp_result.get("validation", {})

    # Step 2 — QP
    qp_result = process_qp(qp_content, qp_filename)
    qp_parsed = qp_result.get("parsed_data", {})
    qp_validation = qp_result.get("validation", {})

    # Step 3 — Marks
    marks_result = process_marks(marks_content, marks_filename)
    marks_validation = {
        "status": marks_result.get("status", "error"),
        "valid": marks_result.get("status") == "success",
    }
    if marks_result.get("message"):
        marks_validation["error"] = marks_result["message"]

    # Step 4 — CO Attainment
    co_attainment = _compute_co_attainment(qp_parsed, marks_result)

    # Add diagnostic warnings if lists are empty
    if not qp_parsed.get("questions"):
        if "errors" not in qp_validation:
            qp_validation["errors"] = []
        qp_validation["errors"].append("DEBUG: No questions were extracted from the Question Paper. Check if the format matches the QP parser rules (e.g. 'Q1', 'a.)', 'CO-1,BL-3[0.5]').")
        qp_validation["valid"] = False

    marks_has_questions = False
    for sheet in marks_result.get("sheets", {}).values():
        if isinstance(sheet, dict) and sheet.get("questions"):
            marks_has_questions = True
            break
            
    if not marks_has_questions:
        marks_validation["error"] = "DEBUG: No question columns were detected in the Marks Excel sheet headers. Make sure columns are named 'Q1', 'Q2', etc."
        marks_validation["valid"] = False
        
    if qp_parsed.get("questions") and marks_has_questions and not co_attainment:
        qp_keys = [q.get("question_no") for q in qp_parsed.get("questions", [])][:5]
        marks_keys = []
        for sheet in marks_result.get("sheets", {}).values():
            if isinstance(sheet, dict) and sheet.get("questions"):
                marks_keys.extend([q.get("question", "") for q in sheet["questions"]])
        marks_keys = marks_keys[:5]
        marks_validation["error"] = f"DEBUG: Names did not match. QP keys: {qp_keys} | Marks keys: {marks_keys}."
        marks_validation["valid"] = False

    # Step 5 — Generate Report
    report_bytes = generate_report(
        cp_parsed=cp_parsed,
        marks_content=marks_content,
        co_attainment=co_attainment,
    )

    return {
        "cp_validation": cp_validation,
        "qp_validation": qp_validation,
        "marks_validation": marks_validation,
        "co_attainment": co_attainment,
        "report_bytes": report_bytes,
    }
