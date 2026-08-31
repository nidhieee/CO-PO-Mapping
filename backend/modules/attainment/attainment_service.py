"""
Attainment Service — orchestrates the full CP + QP + Marks pipeline.

Methodology (NMIMS-style threshold-based attainment):
  1. For each question: threshold = 40% of max_marks.
     question_attainment = (students scoring >= threshold) / total_valid_students * 100
  2. For each CO: weighted average of its questions' attainments,
     weighted by max_marks.
     CO_attainment = Σ(q_attainment * q_max_marks) / Σ(q_max_marks)
"""

import re
import logging
from typing import Dict, List, Tuple

from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks
from modules.report.report_generator import generate_report


# ── Logging ──────────────────────────────────────────────────────
logger = logging.getLogger("attainment")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setLevel(logging.INFO)
    _handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(_handler)


# ══════════════════════════════════════════════════════════════════
# QUESTION ID NORMALIZATION
# ══════════════════════════════════════════════════════════════════

def _normalize_question_id(raw: str) -> str:
    """
    Normalize a question identifier for safe matching between QP and Marks.

    Strips whitespace, lowercases, removes internal spaces.
    Used only as a lookup key — original IDs are preserved in output.

    Examples:  "Q1(a)" → "q1(a)"  |  "Q 1 (A)" → "q1(a)"
    """
    if not raw:
        return ""
    s = str(raw).strip().lower()
    s = re.sub(r'\s+', '', s)
    return s


# ══════════════════════════════════════════════════════════════════
# QP QUESTION LOOKUP
# ══════════════════════════════════════════════════════════════════

def _build_qp_question_lookup(qp_parsed: dict) -> Dict[str, dict]:
    """
    Build a normalized lookup from QP parsed data.

    Returns: {
        "q1(a)": {"co_ids": ["CO2"], "max_marks": 5.0, "raw_q_no": "Q1(a)"},
        ...
    }

    Skips questions with no tagged CO(s) or zero/negative marks. A
    question may carry more than one CO id (qp_schema.QuestionRecord.co_ids
    is a list — the QP pipeline supports multi-CO tagging), so co_ids is
    kept as a list all the way through to CO aggregation instead of being
    collapsed to a single value.
    """
    questions = qp_parsed.get("questions", [])
    lookup: Dict[str, dict] = {}

    for q in questions:
        raw_q_no = q.get("question_no", "")
        co_ids = q.get("co_ids", []) or []
        max_marks = q.get("marks", 0) or 0

        if not raw_q_no or not co_ids or max_marks <= 0:
            continue

        norm_key = _normalize_question_id(raw_q_no)
        if not norm_key:
            continue

        lookup[norm_key] = {
            "co_ids": list(co_ids),
            "max_marks": float(max_marks),
            "raw_q_no": raw_q_no,
        }

    return lookup


# ══════════════════════════════════════════════════════════════════
# MARKS EXTRACTION (per-student)
# ══════════════════════════════════════════════════════════════════

def _extract_marks_by_question(marks_result: dict) -> Dict[str, List[float]]:
    """
    Build a normalized lookup of question → list of valid student marks.

    Reads the "student_marks" field from marks_service output.
    Aggregates across all sheets in the workbook.

    Returns: {
        "q1(a)": [4.5, 3.0, 0.0, 7.0, ...],
        ...
    }

    Invalid/None marks are excluded. Zero is a valid score.
    """
    sheets = marks_result.get("sheets", {})
    marks_lookup: Dict[str, List[float]] = {}

    for sheet_name, sheet_data in sheets.items():
        if not isinstance(sheet_data, dict):
            continue

        student_marks_list = sheet_data.get("student_marks", [])

        for entry in student_marks_list:
            q_id = entry.get("question_id", "")
            raw_marks = entry.get("marks", [])

            if not q_id:
                continue

            norm_key = _normalize_question_id(q_id)
            if not norm_key:
                continue

            # Filter to valid numeric marks only (None/NaN excluded, 0 kept)
            valid_marks = [
                float(m) for m in raw_marks
                if m is not None and isinstance(m, (int, float))
            ]

            if norm_key in marks_lookup:
                # Cross-sheet merge (different sheets, same question)
                marks_lookup[norm_key].extend(valid_marks)
            else:
                marks_lookup[norm_key] = valid_marks

    return marks_lookup


# ══════════════════════════════════════════════════════════════════
# QUESTION RESOLUTION
# ══════════════════════════════════════════════════════════════════

def _get_parent_question_id(raw: str) -> str:
    """
    Extract parent question ID from a normalized or raw question string.
    Examples: 'q1(a)(i)' -> 'q1', 'q2(a)' -> 'q2', 'q3' -> 'q3', '1a' -> '1'
    """
    norm = _normalize_question_id(raw)
    m = re.match(r'^([a-z]*\d+)', norm)
    if m:
        return m.group(1)
    return norm


def _group_qp_questions_by_parent(qp_lookup: Dict[str, dict]) -> Dict[str, List[dict]]:
    """Group QP questions under their normalized parent ID."""
    groups: Dict[str, List[dict]] = {}
    for norm_key, q_info in qp_lookup.items():
        parent_norm = _get_parent_question_id(q_info["raw_q_no"])
        if parent_norm not in groups:
            groups[parent_norm] = []
        groups[parent_norm].append(q_info)
    return groups


def _resolve_questions_against_marks(
    qp_lookup: Dict[str, dict],
    marks_lookup: Dict[str, List[float]]
) -> Tuple[List[dict], List[str]]:
    """
    Resolve QP questions against available marks columns.
    Handles exact matches, and safely collapses parent matches if subquestions share the same CO.
    """
    resolved: List[dict] = []
    warnings: List[str] = []
    
    groups = _group_qp_questions_by_parent(qp_lookup)
    
    for parent_norm, q_list in groups.items():
        exact_matches = []
        unmatched = []
        for q in q_list:
            norm_key = _normalize_question_id(q["raw_q_no"])
            if norm_key in marks_lookup:
                exact_matches.append(q)
            else:
                unmatched.append(q)
                
        # Case A: All subquestions have exact match
        if len(exact_matches) == len(q_list):
            for q in exact_matches:
                norm_key = _normalize_question_id(q["raw_q_no"])
                resolved.append({
                    "question_no": q["raw_q_no"],
                    "source_type": "exact",
                    "original_questions": [q["raw_q_no"]],
                    "co_ids": q["co_ids"],
                    "max_marks": q["max_marks"],
                    "marks_column": norm_key,
                    "student_marks": marks_lookup[norm_key]
                })

        # Case B/C: No exact matches, but parent marks exist
        elif len(unmatched) == len(q_list) and parent_norm in marks_lookup:
            co_id_sets = {tuple(sorted(q["co_ids"])) for q in q_list}
            if len(co_id_sets) == 1:
                # Case B: Same CO set, safe to collapse
                co_ids = list(co_id_sets.pop())
                total_marks = sum(q["max_marks"] for q in q_list)

                # Try to derive a nice parent label (e.g. Q1 instead of q1)
                parent_raw = q_list[0]["raw_q_no"].split('(')[0].strip()
                if not parent_raw:
                    parent_raw = parent_norm.upper()

                resolved.append({
                    "question_no": parent_raw,
                    "source_type": "parent_collapsed",
                    "original_questions": [q["raw_q_no"] for q in q_list],
                    "co_ids": co_ids,
                    "max_marks": total_marks,
                    "marks_column": parent_norm,
                    "student_marks": marks_lookup[parent_norm]
                })
            else:
                # Case C: Mixed CO sets, unsafe to collapse
                warnings.append(
                    f"Parent question '{parent_norm}' has only aggregate marks but its subquestions "
                    f"map to different CO sets ({co_id_sets}). Skipped due to insufficient granularity."
                )

        # Case D / Mixed: Neither full exact nor safe parent
        else:
            if parent_norm in marks_lookup and len(exact_matches) > 0:
                warnings.append(
                    f"Parent question '{parent_norm}' has both exact subquestion marks and aggregate parent marks. "
                    f"Using exact matches and skipping unresolved subquestions to avoid double counting."
                )

            for q in exact_matches:
                norm_key = _normalize_question_id(q["raw_q_no"])
                resolved.append({
                    "question_no": q["raw_q_no"],
                    "source_type": "exact",
                    "original_questions": [q["raw_q_no"]],
                    "co_ids": q["co_ids"],
                    "max_marks": q["max_marks"],
                    "marks_column": norm_key,
                    "student_marks": marks_lookup[norm_key]
                })
            for q in unmatched:
                warnings.append(f"QP question '{q['raw_q_no']}' — no marks match found; skipped.")

    # Sort resolved questions
    def _q_sort_key(entry):
        m = re.match(r'Q(\d+)', entry["question_no"], re.IGNORECASE)
        num = int(m.group(1)) if m else 0
        return (num, entry["question_no"].lower())

    resolved.sort(key=_q_sort_key)
    return resolved, warnings


# ══════════════════════════════════════════════════════════════════
# QUESTION-LEVEL THRESHOLD ATTAINMENT
# ══════════════════════════════════════════════════════════════════

def _compute_question_attainment(
    resolved_questions: List[dict]
) -> List[dict]:
    """
    Compute threshold-based attainment for each resolved question.
    """
    results: List[dict] = []

    for r_q in resolved_questions:
        student_marks = r_q["student_marks"]
        max_marks = r_q["max_marks"]
        
        threshold = 0.40 * max_marks
        total_students = len(student_marks)
        students_above = sum(1 for m in student_marks if m >= threshold)

        attainment_pct = round((students_above / total_students) * 100, 1) if total_students > 0 else 0.0

        results.append({
            "question_no": r_q["question_no"],
            "resolution_type": r_q["source_type"],
            "original_questions": r_q["original_questions"],
            "co_ids": r_q["co_ids"],
            "max_marks": max_marks,
            "threshold_marks": round(threshold, 2),
            "students_above_threshold": students_above,
            "total_students": total_students,
            "attainment_pct": attainment_pct,
        })

    return results


# ══════════════════════════════════════════════════════════════════
# CO-LEVEL WEIGHTED ATTAINMENT
# ══════════════════════════════════════════════════════════════════

def _compute_co_attainment_from_questions(question_attainment: List[dict]) -> List[dict]:
    """
    Compute CO-level attainment using weighted average of question attainments.

    Weight = max_marks of each question.
    CO_attainment = Σ(q_attainment_pct × q_max_marks) / Σ(q_max_marks)

    A question tagged with more than one CO contributes its full
    (attainment_pct, max_marks) weight to every CO it is tagged with —
    the question's marks aren't split across COs, since the threshold
    result reflects evidence for each mapped outcome independently.

    Returns sorted list by CO number.
    """
    co_data: Dict[str, dict] = {}

    for q in question_attainment:
        max_marks = q["max_marks"]
        att_pct = q["attainment_pct"]

        for co in q["co_ids"]:
            if co not in co_data:
                co_data[co] = {"weighted_sum": 0.0, "weight_total": 0.0}

            co_data[co]["weighted_sum"] += att_pct * max_marks
            co_data[co]["weight_total"] += max_marks

    results: List[dict] = []
    for co, data in co_data.items():
        pct = round(data["weighted_sum"] / data["weight_total"], 1) if data["weight_total"] > 0 else 0.0
        results.append({"co": co, "attainment_pct": pct})

    # Sort by CO number (CO1, CO2, ..., CO10)
    def _co_sort_key(entry):
        m = re.search(r'\d+', entry["co"])
        return int(m.group()) if m else 0

    results.sort(key=_co_sort_key)
    return results


# ══════════════════════════════════════════════════════════════════
# MAIN PIPELINE
# ══════════════════════════════════════════════════════════════════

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
      1. Process CP  → parsed data + validation
      2. Process QP  → parsed data + validation
      3. Process Marks → per-student marks + averages
      4. Build QP question lookup
      5. Build marks per-question student arrays
      6. Compute question-level threshold attainment (40% rule)
      7. Compute CO-level weighted attainment
      8. Generate Excel report (with formulas)

    Returns dict with cp/qp/marks validation, question_attainment,
    co_attainment, and report_bytes.
    """
    # ── Step 1: CP ───────────────────────────────────────────────
    cp_result = process_cp(cp_content, cp_filename)
    cp_parsed = cp_result.get("parsed_data", {})
    cp_validation = cp_result.get("validation", {})
    logger.info(
        "CP validation %s (score: %s)",
        "PASS" if cp_validation.get("valid") else "FAIL",
        cp_validation.get("score", "N/A"),
    )

    # ── Step 2: QP ───────────────────────────────────────────────
    validated_cos = [
        {"id": co.get("id", ""), "description": co.get("description", "")}
        for co in cp_parsed.get("course_outcomes", [])
        if co.get("id")
    ]
    qp_result = process_qp(qp_content, qp_filename, validated_cos=validated_cos)
    qp_parsed = qp_result.get("parsed_data", {})
    qp_validation = qp_result.get("validation", {})
    logger.info(
        "QP validation %s (score: %s)",
        "PASS" if qp_validation.get("valid") else "FAIL",
        qp_validation.get("score", "N/A"),
    )

    # ── Step 3: Marks ────────────────────────────────────────────
    marks_result = process_marks(marks_content, marks_filename)
    marks_validation = {
        "status": marks_result.get("status", "error"),
        "valid": marks_result.get("status") == "success",
    }
    if marks_result.get("message"):
        marks_validation["error"] = marks_result["message"]
    logger.info(
        "Marks validation %s",
        "PASS" if marks_validation.get("valid") else "FAIL",
    )

    # ── Step 4: Build QP question lookup ─────────────────────────
    qp_lookup = _build_qp_question_lookup(qp_parsed)

    if not qp_lookup:
        logger.error("No valid questions extracted from QP.")
        if "errors" not in qp_validation:
            qp_validation["errors"] = []
        qp_validation["errors"].append(
            "No questions with valid CO and marks were extracted from the Question Paper."
        )
        qp_validation["valid"] = False

    # ── Step 5: Build marks per-question student arrays ──────────
    marks_lookup = _extract_marks_by_question(marks_result)

    if not marks_lookup:
        logger.error("No student marks columns detected.")
        marks_validation["error"] = (
            "No question columns with student marks were detected in the Marks file."
        )
        marks_validation["valid"] = False

    # ── Step 6: Question-level threshold attainment ──────────────
    question_attainment = []
    att_warnings = []

    if qp_lookup and marks_lookup:
        resolved_questions, att_warnings = _resolve_questions_against_marks(
            qp_lookup, marks_lookup
        )
        for w in att_warnings:
            logger.warning(w)
            
        logger.info("Resolved %d questions for attainment", len(resolved_questions))
        
        if resolved_questions:
            question_attainment = _compute_question_attainment(resolved_questions)

    logger.info("Question attainment computed: %d questions", len(question_attainment))

    # If we have QP and Marks but zero matches, provide diagnostic info
    if qp_lookup and marks_lookup and not question_attainment:
        qp_keys = list(qp_lookup.keys())[:8]
        marks_keys = list(marks_lookup.keys())[:8]
        logger.error(
            "No questions matched. QP keys: %s | Marks keys: %s",
            qp_keys, marks_keys,
        )
        marks_validation["error"] = (
            f"Question IDs did not match between QP and Marks. "
            f"QP (sample): {qp_keys} | Marks (sample): {marks_keys}"
        )
        marks_validation["valid"] = False

    # ── Step 7: CO-level weighted attainment ─────────────────────
    co_attainment = _compute_co_attainment_from_questions(question_attainment)
    logger.info("CO attainment computed: %d COs", len(co_attainment))

    # ── Step 8: Generate Report ──────────────────────────────────
    report_bytes = generate_report(
        cp_parsed=cp_parsed,
        co_attainment=co_attainment,
        question_attainment=question_attainment,
    )

    return {
        "cp_validation": cp_validation,
        "qp_validation": qp_validation,
        "marks_validation": marks_validation,
        "question_attainment": question_attainment,
        "co_attainment": co_attainment,
        "report_bytes": report_bytes,
    }
