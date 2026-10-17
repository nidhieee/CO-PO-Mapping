"""Class Attainment Workbook Generator (T4.2, DEC-29, DEC-84–DEC-90).

Builds the class-level end-of-semester workbook in the layout of the NBA DLD
template with LIVE Excel formulas (no hard-coded calculation results).

Sheets generated:
  1. Course Details: program, course, semester, academic year, instructor.
  2. Mapping (POs+SOs): PO/PSO lists, CO list, CO x PO/PSO grid (H/M/L -> 3/2/1), legend.
  3. Assessment Tools(List): Sr. No., assessment tool, marks from scheme.
  4. One "<Assessment>(Details & Grades)" sheet per assessment card:
     - Question table (Sr. No., question text, marks, CO flags)
     - Grades table (SAP ID, Name, question columns, Total =SUM)
     - Max marks row
     - Student rows
     - Per question: COs,
       "Students passing" =COUNTIF(range, ">="&0.40*max),
       "Students attempting" =COUNT(range) (blank/AB not counted),
       "% Attainment" =passing/attempting*100 (IFERROR -> blank)
     - "Average % Attainment" per CO =AVERAGE of that CO's question % cells
  5. CO Attainment Analysis:
     - Consolidated per-student table linking each student's cells from the Details sheets
       via IFERROR(INDEX(..., MATCH(...)), "")
     - Attempting / passing / % rows with formulas
     - "CO Attainment through Direct Assessment Tools" table linking Details sheet Average %
       cells, scheme weights, and "Final CO attainment" = weighted average over non-blank
       (SUMPRODUCT / SUMPRODUCT of weights with ISNUMBER)
     - PO/PSO table = SUMPRODUCT(strength, CO %) / SUM(strength)

Excludes the two survey sheets.
"""

from __future__ import annotations

import re
from decimal import Decimal
from io import BytesIO
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import quote_sheetname

from modules.attainment.engine import ATTAINMENT_THRESHOLD
from services.file_utils import normalize_strength

FONT_NAME = "Calibri"

HEADER_FONT = Font(name=FONT_NAME, bold=True, size=11, color="000000")
LABEL_FONT = Font(name=FONT_NAME, bold=True, size=11)
NORMAL_FONT = Font(name=FONT_NAME, size=11)
SECTION_FONT = Font(name=FONT_NAME, bold=True, size=12, color="2F5496")

LABEL_FILL = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")
VALUE_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
HEADER_FILL = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")

LOW_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
MED_FILL = PatternFill(start_color="548235", end_color="548235", fill_type="solid")
HIGH_FILL = PatternFill(start_color="9DC3E6", end_color="9DC3E6", fill_type="solid")

THIN = Side(style="thin", color="CBD5E1")
THIN_BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")
LEFT_ALIGN = Alignment(horizontal="left", vertical="center")
LEFT_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)

_STRENGTH_INT_TO_FILL = {1: LOW_FILL, 2: MED_FILL, 3: HIGH_FILL}
_STRENGTH_INT_TO_LETTER = {1: "L", 2: "M", 3: "H"}


def _cell(
    ws,
    row: int,
    col: int,
    value: Any = None,
    font: Font = NORMAL_FONT,
    fill: Optional[PatternFill] = None,
    align: Alignment = CENTER,
    border: Optional[Border] = THIN_BORDER,
    number_format: Optional[str] = None,
):
    c = ws.cell(row=row, column=col, value=value)
    if font:
        c.font = font
    if align:
        c.alignment = align
    if border:
        c.border = border
    if fill:
        c.fill = fill
    if number_format:
        c.number_format = number_format
    return c


def _strength_fill(value: Any) -> Optional[PatternFill]:
    s = normalize_strength(value)
    return _STRENGTH_INT_TO_FILL.get(s)


def _strength_letter(value: Any) -> str:
    s = normalize_strength(value)
    return _STRENGTH_INT_TO_LETTER.get(s, "")


def _num_sort_key(id_str: str) -> int:
    m = re.search(r"\d+", str(id_str))
    return int(m.group()) if m else 0


def sanitize_sheet_title(name: str) -> str:
    r"""Excel sheet title: max 31 characters, cannot contain : \ / ? * [ ]"""
    clean = re.sub(r'[:\\/?*\[\]]+', "-", name).strip()
    return clean[:31] if len(clean) > 31 else clean


def generate_class_attainment_workbook(
    *,
    program_name: str,
    course_name: str,
    semester: str,
    academic_year: str,
    instructor: str,
    course_outcomes: list[dict],
    program_outcomes: list[dict],
    program_specific_outcomes: list[dict],
    co_po_mappings: dict[str, dict[str, Any]],
    assessment_scheme: list[dict],
    assessments_data: list[dict],
    all_students: list[dict],
    threshold: Decimal = ATTAINMENT_THRESHOLD,
) -> bytes:
    """
    Builds the complete Class Attainment Workbook (DLD template format).

    course_outcomes: [{"id": ..., "code": "CO1", "description": ...}]
    program_outcomes: [{"id": ..., "code": "PO1", "description": ...}]
    program_specific_outcomes: [{"id": ..., "code": "PSO1", "description": ...}]
    co_po_mappings: {"CO1": {"PO1": 3, "PSO1": 2}}
    assessment_scheme: [{"tool": "Class Test-1", "marks": "20 (Scaled down to 10)"}]
    assessments_data: [
        {
            "id": UUID,
            "name": "Class Test 1",
            "type": "Mid-Term",
            "weight": Decimal(10),
            "is_marks_only": False,
            "questions": [
                {"id": UUID, "label": "Q1", "text": "...", "max_marks": Decimal(10), "co_codes": ["CO1"]}
            ],
            "tested_co_codes": ["CO1"],
            "students": [
                {"id": UUID, "sap_id": "60001", "name": "Alice", "marks": {"Q1": 8.0}}
            ]
        }
    ]
    all_students: [{"sap_id": "60001", "name": "Alice"}, ...]
    """
    wb = Workbook()

    # 1. Course Details
    _write_course_details(
        wb,
        program_name=program_name,
        course_name=course_name,
        semester=semester,
        academic_year=academic_year,
        instructor=instructor,
    )

    # 2. Mapping (POs+SOs)
    _write_mapping_sheet(
        wb,
        cos=course_outcomes,
        pos=program_outcomes,
        psos=program_specific_outcomes,
        mappings=co_po_mappings,
    )

    # 3. Assessment Tools(List)
    _write_assessment_tools_list(
        wb,
        scheme=assessment_scheme,
    )

    # 4. Assessment Details & Grades sheets
    sheet_info: list[dict] = []
    for asm in assessments_data:
        info = _write_assessment_details_grades(
            wb,
            assessment=asm,
            course_outcomes=course_outcomes,
            threshold=threshold,
        )
        sheet_info.append(info)

    # 5. CO Attainment Analysis
    _write_co_attainment_analysis(
        wb,
        assessments=assessments_data,
        sheet_info=sheet_info,
        course_outcomes=course_outcomes,
        program_outcomes=program_outcomes,
        program_specific_outcomes=program_specific_outcomes,
        co_po_mappings=co_po_mappings,
        all_students=all_students,
        threshold=threshold,
    )

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ══════════════════════════════════════════════════════════════════
# SHEET 1: Course Details
# ══════════════════════════════════════════════════════════════════

def _write_course_details(
    wb: Workbook,
    *,
    program_name: str,
    course_name: str,
    semester: str,
    academic_year: str,
    instructor: str,
):
    ws = wb.active
    ws.title = "Course Details"

    rows = [
        ("Program Name:", program_name),
        ("Course Name:", course_name),
        ("Semester:", semester),
        ("Academic Year:", academic_year),
        ("Course Instructor:", instructor),
        (None, None),
        ("Theory Hours per week", ""),
        ("Lab Hours per week", ""),
        ("Tutorial Hours per week", ""),
    ]

    for i, (label, value) in enumerate(rows, start=1):
        if label is None:
            continue
        _cell(ws, i, 1, label, font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
        _cell(ws, i, 2, value, font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 30


# ══════════════════════════════════════════════════════════════════
# SHEET 2: Mapping (POs+SOs)
# ══════════════════════════════════════════════════════════════════

def _write_mapping_sheet(
    wb: Workbook,
    *,
    cos: list[dict],
    pos: list[dict],
    psos: list[dict],
    mappings: dict[str, dict[str, Any]],
):
    ws = wb.create_sheet(title="Mapping (POs+SOs)")

    all_outcomes = [*pos, *psos]

    # Section A: Program Outcomes list (Col A & B)
    _cell(ws, 1, 1, "Program Outcomes:", font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    for i, po in enumerate(all_outcomes, start=2):
        _cell(ws, i, 1, po.get("code", ""), font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
        _cell(ws, i, 2, po.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
    po_last_row = 1 + max(len(all_outcomes), 1)

    # Section B: Course Outcomes list (Col A & B below POs)
    co_section_row = po_last_row + 2
    _cell(ws, co_section_row, 1, "Course Outcomes:", font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    for i, co in enumerate(cos, start=co_section_row + 1):
        _cell(ws, i, 1, co.get("code", ""), font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
        _cell(ws, i, 2, co.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)

    # Section C: Mapping Grid (Starts at Column D)
    map_col_start = 4
    _cell(ws, 2, map_col_start, "Mapping of COs to POs & PSOs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_WRAP)
    for j, po in enumerate(all_outcomes):
        _cell(ws, 2, map_col_start + 1 + j, po.get("code", ""), font=HEADER_FONT, fill=HEADER_FILL)

    for i, co in enumerate(cos, start=3):
        co_code = co.get("code", "")
        _cell(ws, i, map_col_start, co_code, font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
        row_map = mappings.get(co_code, {})
        for j, po in enumerate(all_outcomes):
            po_code = po.get("code", "")
            raw_val = row_map.get(po_code)
            letter = _strength_letter(raw_val)
            c = _cell(ws, i, map_col_start + 1 + j, letter, font=NORMAL_FONT, fill=VALUE_FILL)
            f = _strength_fill(raw_val)
            if f:
                c.fill = f

    legend_row = 3 + len(cos) + 1
    _cell(
        ws,
        legend_row,
        map_col_start,
        "Yellow-Low (1), Green-Medium (2), Blue-High (3) Mapping",
        font=NORMAL_FONT,
        border=None,
        align=LEFT_ALIGN,
    )

    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 50
    ws.column_dimensions["C"].width = 3
    ws.column_dimensions["D"].width = 14
    for j in range(len(all_outcomes)):
        ws.column_dimensions[get_column_letter(map_col_start + 1 + j)].width = 9


# ══════════════════════════════════════════════════════════════════
# SHEET 3: Assessment Tools(List)
# ══════════════════════════════════════════════════════════════════

def _write_assessment_tools_list(wb: Workbook, *, scheme: list[dict]):
    ws = wb.create_sheet(title="Assessment Tools(List)")

    headers = ["Sr. No.", "Assessment Tool", "Marks"]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    for i, item in enumerate(scheme, start=1):
        row = i + 1
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, item.get("tool", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)
        _cell(ws, row, 3, item.get("marks", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 36
    ws.column_dimensions["C"].width = 24


# ══════════════════════════════════════════════════════════════════
# SHEETS 4+: <Assessment>(Details & Grades)
# ══════════════════════════════════════════════════════════════════

def _write_assessment_details_grades(
    wb: Workbook,
    *,
    assessment: dict,
    course_outcomes: list[dict],
    threshold: Decimal = ATTAINMENT_THRESHOLD,
) -> dict:
    name = assessment.get("name", "Assessment")
    raw_title = f"{name}(Details & Grades)"
    # Enforce Excel 31 character limit
    if len(raw_title) > 31:
        base = name[: 31 - len("(Details & Grades)")]
        raw_title = f"{base}(Details & Grades)"
    sheet_title = sanitize_sheet_title(raw_title)
    # Ensure sheet title uniqueness in workbook
    existing = set(wb.sheetnames)
    suffix = 1
    orig_title = sheet_title
    while sheet_title in existing:
        sheet_title = sanitize_sheet_title(f"{orig_title[:28]}_{suffix}")
        suffix += 1

    ws = wb.create_sheet(title=sheet_title)

    cos = course_outcomes
    n_co = len(cos)
    is_marks_only = assessment.get("is_marks_only", False)
    questions = assessment.get("questions") or []
    if is_marks_only or not questions:
        questions = [{
            "id": "marks",
            "label": "Marks",
            "text": name,
            "max_marks": Decimal(assessment.get("weight") or 20),
            "co_codes": assessment.get("tested_co_codes", [c.get("code") for c in cos]),
        }]

    # Row 1: Assessment Name & Mapping header
    _cell(ws, 1, 1, "Assesment Name:", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    ws.merge_cells(start_row=1, start_column=2, end_row=1, end_column=3)
    _cell(ws, 1, 2, name, font=LABEL_FONT, fill=VALUE_FILL)
    if n_co:
        ws.merge_cells(start_row=1, start_column=4, end_row=1, end_column=3 + n_co)
    _cell(ws, 1, 4, "Mapping", font=LABEL_FONT, fill=LABEL_FILL)

    # Row 2: Question Table Header
    _cell(ws, 2, 1, "Sr. No.", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, 2, 2, "Assessment Topic / Question", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, 2, 3, "Marks", font=LABEL_FONT, fill=LABEL_FILL)
    for j, co in enumerate(cos):
        _cell(ws, 2, 4 + j, co.get("code", ""), font=LABEL_FONT, fill=LABEL_FILL)

    row = 3
    for i, q in enumerate(questions, start=1):
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, q.get("text", q.get("label", "")), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
        _cell(ws, row, 3, float(q.get("max_marks", 0)), font=NORMAL_FONT, fill=VALUE_FILL)
        q_cos = set(q.get("co_codes") or [])
        for j, co in enumerate(cos):
            c_code = co.get("code", "")
            if c_code in q_cos:
                _cell(ws, row, 4 + j, "H", font=NORMAL_FONT, fill=HIGH_FILL)
            else:
                _cell(ws, row, 4 + j, "", font=NORMAL_FONT, fill=VALUE_FILL)
        row += 1

    spacer_row = row
    row += 1

    # Grades section
    n_q = len(questions)
    total_grade_cols = n_q + 1  # questions + Total column
    grades_header_row = row
    ws.merge_cells(start_row=grades_header_row, start_column=3, end_row=grades_header_row, end_column=2 + total_grade_cols)
    _cell(ws, grades_header_row, 3, "Grades", font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    id_header_row = row
    _cell(ws, id_header_row, 1, "SAP ID", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, id_header_row, 2, "Name of Student", font=LABEL_FONT, fill=LABEL_FILL)
    q_col_letters: list[str] = []
    for j, q in enumerate(questions):
        col_idx = 3 + j
        _cell(ws, id_header_row, col_idx, q.get("label", f"Q{j+1}"), font=LABEL_FONT, fill=LABEL_FILL)
        q_col_letters.append(get_column_letter(col_idx))
    total_col_idx = 3 + n_q
    total_col_letter = get_column_letter(total_col_idx)
    _cell(ws, id_header_row, total_col_idx, "Total", font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    max_marks_row = row
    _cell(ws, max_marks_row, 1, "", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, max_marks_row, 2, "Max Marks", font=LABEL_FONT, fill=LABEL_FILL)
    for j, q in enumerate(questions):
        _cell(ws, max_marks_row, 3 + j, float(q.get("max_marks", 0)), font=NORMAL_FONT, fill=LABEL_FILL)
    first_q_col = q_col_letters[0]
    last_q_col = q_col_letters[-1]
    _cell(
        ws,
        max_marks_row,
        total_col_idx,
        f"=SUM({first_q_col}{max_marks_row}:{last_q_col}{max_marks_row})",
        font=LABEL_FONT,
        fill=LABEL_FILL,
    )
    row += 1

    data_start_row = row
    students = assessment.get("students") or []
    for s_i, student in enumerate(students):
        r = data_start_row + s_i
        _cell(ws, r, 1, student.get("sap_id", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, r, 2, student.get("name", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)
        marks_dict = student.get("marks", {})
        for j, q in enumerate(questions):
            col_idx = 3 + j
            # Lookup by question label or id
            val = marks_dict.get(q.get("label"))
            if val is None:
                val = marks_dict.get(str(q.get("id")))
            if val is not None and val != "":
                if isinstance(val, (int, float, Decimal)):
                    _cell(ws, r, col_idx, float(val), font=NORMAL_FONT, fill=VALUE_FILL)
                else:
                    _cell(ws, r, col_idx, str(val), font=NORMAL_FONT, fill=VALUE_FILL)
            else:
                _cell(ws, r, col_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)

        _cell(
            ws,
            r,
            total_col_idx,
            f"=SUM({first_q_col}{r}:{last_q_col}{r})",
            font=NORMAL_FONT,
            fill=VALUE_FILL,
        )

    data_end_row = data_start_row + max(len(students), 1) - 1
    if not students:
        _cell(ws, data_start_row, 1, "", font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, data_start_row, 2, "", font=NORMAL_FONT, fill=VALUE_FILL)
        for j in range(total_grade_cols):
            _cell(ws, data_start_row, 3 + j, "", font=NORMAL_FONT, fill=VALUE_FILL)
        data_end_row = data_start_row

    row = data_end_row + 1

    # Analysis rows per question
    r_cos = row
    _cell(ws, r_cos, 2, "COs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    for j, q in enumerate(questions):
        joined_cos = ", ".join(q.get("co_codes") or [])
        _cell(ws, r_cos, 3 + j, joined_cos, font=NORMAL_FONT, fill=VALUE_FILL)
    _cell(ws, r_cos, total_col_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)
    row += 1

    r_passing = row
    _cell(ws, r_passing, 2, "Students passing", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    thresh_val = float(threshold)
    for j in range(n_q):
        c_let = q_col_letters[j]
        rng = f"{c_let}{data_start_row}:{c_let}{data_end_row}"
        formula = f'=COUNTIF({rng},">="&{thresh_val}*{c_let}{max_marks_row})'
        _cell(ws, r_passing, 3 + j, formula, font=NORMAL_FONT, fill=VALUE_FILL)
    _cell(ws, r_passing, total_col_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)
    row += 1

    r_attempting = row
    _cell(ws, r_attempting, 2, "Students attempting", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    for j in range(n_q):
        c_let = q_col_letters[j]
        rng = f"{c_let}{data_start_row}:{c_let}{data_end_row}"
        formula = f"=COUNT({rng})"
        _cell(ws, r_attempting, 3 + j, formula, font=NORMAL_FONT, fill=VALUE_FILL)
    _cell(ws, r_attempting, total_col_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)
    row += 1

    r_pct = row
    _cell(ws, r_pct, 2, "% Attainment", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    for j in range(n_q):
        c_let = q_col_letters[j]
        formula = f'=IFERROR({c_let}{r_passing}/{c_let}{r_attempting}*100,"")'
        _cell(ws, r_pct, 3 + j, formula, font=NORMAL_FONT, fill=VALUE_FILL, number_format="0.00")
    _cell(ws, r_pct, total_col_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)
    row += 2

    # Average % Attainment per CO table
    r_co_header = row
    _cell(ws, r_co_header, 1, "Course Outcomes", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_co_header, 2, "Average % Attainment", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    row += 1

    co_cell_refs: dict[str, str] = {}
    for i, co in enumerate(cos):
        r_co = r_co_header + 1 + i
        co_code = co.get("code", "")
        _cell(ws, r_co, 1, co_code, font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

        # Questions tagged with this CO
        matching_q_cols = [
            q_col_letters[j]
            for j, q in enumerate(questions)
            if co_code in (q.get("co_codes") or [])
        ]
        if matching_q_cols:
            refs = ",".join(f"{col}{r_pct}" for col in matching_q_cols)
            formula = f"=AVERAGE({refs})"
            _cell(ws, r_co, 2, formula, font=NORMAL_FONT, fill=VALUE_FILL, number_format="0.00")
        else:
            _cell(ws, r_co, 2, "", font=NORMAL_FONT, fill=VALUE_FILL)
        co_cell_refs[co_code] = f"B{r_co}"

    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 36
    for j in range(n_q):
        ws.column_dimensions[q_col_letters[j]].width = max(10, len(questions[j].get("label", "")) + 3)
    ws.column_dimensions[total_col_letter].width = 12
    ws.freeze_panes = ws.cell(data_start_row, 3)

    return {
        "assessment_id": assessment.get("id"),
        "name": name,
        "sheet_title": sheet_title,
        "questions": questions,
        "q_col_letters": q_col_letters,
        "data_start_row": data_start_row,
        "data_end_row": data_end_row,
        "r_pct": r_pct,
        "co_cell_refs": co_cell_refs,
    }


# ══════════════════════════════════════════════════════════════════
# SHEET 5: CO Attainment Analysis (Consolidated Sheet)
# ══════════════════════════════════════════════════════════════════

def _write_co_attainment_analysis(
    wb: Workbook,
    *,
    assessments: list[dict],
    sheet_info: list[dict],
    course_outcomes: list[dict],
    program_outcomes: list[dict],
    program_specific_outcomes: list[dict],
    co_po_mappings: dict[str, dict[str, Any]],
    all_students: list[dict],
    threshold: Decimal = ATTAINMENT_THRESHOLD,
):
    ws = wb.create_sheet(title="CO Attainment Analysis")

    # Header labels
    _cell(ws, 1, 1, "Consolidated Student Marks", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    _cell(ws, 2, 1, "Mapping to COs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    _cell(ws, 3, 1, "Max Marks", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    _cell(ws, 4, 1, "SAP ID", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, 4, 2, "Name of Student", font=LABEL_FONT, fill=LABEL_FILL)

    col = 3
    q_col_map: list[dict] = []

    for asm, s_info in zip(assessments, sheet_info):
        qs = s_info["questions"]
        n_q = len(qs)
        if n_q == 0:
            continue
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + n_q - 1)
        _cell(ws, 1, col, asm.get("name", ""), font=LABEL_FONT, fill=LABEL_FILL)

        for j, q in enumerate(qs):
            cur_col = col + j
            co_tags = ", ".join(q.get("co_codes") or [])
            _cell(ws, 2, cur_col, co_tags, font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, 3, cur_col, float(q.get("max_marks", 0)), font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, 4, cur_col, q.get("label", f"Q{j+1}"), font=LABEL_FONT, fill=LABEL_FILL)
            q_col_map.append({
                "col_idx": cur_col,
                "col_letter": get_column_letter(cur_col),
                "sheet_title": s_info["sheet_title"],
                "src_col": s_info["q_col_letters"][j],
                "data_start": s_info["data_start_row"],
                "data_end": s_info["data_end_row"],
                "max_marks": float(q.get("max_marks", 0)),
            })
        col += n_q

    # Student rows
    data_start_row = 5
    for s_i, student in enumerate(all_students):
        r = data_start_row + s_i
        sap = student.get("sap_id", "")
        _cell(ws, r, 1, sap, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, r, 2, student.get("name", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

        for q_entry in q_col_map:
            s_title = quote_sheetname(q_entry["sheet_title"])
            s_col = q_entry["src_col"]
            d_start = q_entry["data_start"]
            d_end = q_entry["data_end"]
            # Dynamic lookup linking to the student's cell in the Details sheet
            formula = (
                f'=IFERROR(INDEX({s_title}!${s_col}${d_start}:${s_col}${d_end},'
                f'MATCH($A{r},{s_title}!$A${d_start}:$A${d_end},0)),"")'
            )
            _cell(ws, r, q_entry["col_idx"], formula, font=NORMAL_FONT, fill=VALUE_FILL)

    data_end_row = data_start_row + max(len(all_students), 1) - 1
    if not all_students:
        _cell(ws, data_start_row, 1, "", font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, data_start_row, 2, "", font=NORMAL_FONT, fill=VALUE_FILL)
        for q_entry in q_col_map:
            _cell(ws, data_start_row, q_entry["col_idx"], "", font=NORMAL_FONT, fill=VALUE_FILL)
        data_end_row = data_start_row

    row = data_end_row + 1

    # Attempting / Passing / % rows for the consolidated table
    r_attempting = row
    _cell(ws, r_attempting, 2, "Students attempting", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    for q_entry in q_col_map:
        c_let = q_entry["col_letter"]
        rng = f"{c_let}{data_start_row}:{c_let}{data_end_row}"
        _cell(ws, r_attempting, q_entry["col_idx"], f"=COUNT({rng})", font=NORMAL_FONT, fill=VALUE_FILL)
    row += 1

    r_passing = row
    _cell(ws, r_passing, 2, "Students passing", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    thresh_val = float(threshold)
    for q_entry in q_col_map:
        c_let = q_entry["col_letter"]
        rng = f"{c_let}{data_start_row}:{c_let}{data_end_row}"
        _cell(
            ws,
            r_passing,
            q_entry["col_idx"],
            f'=COUNTIF({rng},">="&{thresh_val}*{c_let}$3)',
            font=NORMAL_FONT,
            fill=VALUE_FILL,
        )
    row += 1

    r_pct = row
    _cell(ws, r_pct, 2, "% Attainment", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
    for q_entry in q_col_map:
        c_let = q_entry["col_letter"]
        _cell(
            ws,
            r_pct,
            q_entry["col_idx"],
            f'=IFERROR({c_let}{r_passing}/{c_let}{r_attempting}*100,"")',
            font=NORMAL_FONT,
            fill=VALUE_FILL,
            number_format="0.00",
        )
    row += 3

    # ══════════════════════════════════════════════════════════════════
    # TABLE: CO Attainment through Direct Assessment Tools
    # ══════════════════════════════════════════════════════════════════
    r_direct_title = row
    _cell(ws, r_direct_title, 1, "CO Attainment through Direct Assessment Tools", font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    row += 1

    r_direct_header = row
    _cell(ws, r_direct_header, 1, "Assessment Tool", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_direct_header, 2, "Weight", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    co_col_indices: dict[str, int] = {}
    for j, co in enumerate(course_outcomes):
        col_idx = 3 + j
        co_code = co.get("code", "")
        _cell(ws, r_direct_header, col_idx, co_code, font=LABEL_FONT, fill=HEADER_FILL)
        co_col_indices[co_code] = col_idx
    row += 1

    r_asm_start = row
    for asm, s_info in zip(assessments, sheet_info):
        r_asm = row
        _cell(ws, r_asm, 1, asm.get("name", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)
        weight_val = float(asm.get("weight") or 0)
        _cell(ws, r_asm, 2, weight_val, font=NORMAL_FONT, fill=VALUE_FILL)

        s_title = quote_sheetname(s_info["sheet_title"])
        for co in course_outcomes:
            co_code = co.get("code", "")
            c_idx = co_col_indices[co_code]
            cell_ref = s_info["co_cell_refs"].get(co_code)
            if cell_ref:
                # Link to the assessment sheet's Average % cell
                _cell(ws, r_asm, c_idx, f"={s_title}!{cell_ref}", font=NORMAL_FONT, fill=VALUE_FILL, number_format="0.00")
            else:
                _cell(ws, r_asm, c_idx, "", font=NORMAL_FONT, fill=VALUE_FILL)
        row += 1

    r_asm_end = row - 1 if row > r_asm_start else r_asm_start

    # Row: Final CO attainment = weighted average over non-blank
    r_final_co = row
    _cell(ws, r_final_co, 1, "Final CO attainment", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_final_co, 2, "", font=NORMAL_FONT, fill=HEADER_FILL)

    for co in course_outcomes:
        co_code = co.get("code", "")
        c_idx = co_col_indices[co_code]
        c_let = get_column_letter(c_idx)
        # SUMPRODUCT / SUMPRODUCT of weights with ISNUMBER
        formula = (
            f'=IFERROR(SUMPRODUCT($B${r_asm_start}:$B${r_asm_end}, {c_let}${r_asm_start}:{c_let}${r_asm_end}) / '
            f'SUMPRODUCT($B${r_asm_start}:$B${r_asm_end}, --ISNUMBER({c_let}${r_asm_start}:{c_let}${r_asm_end})), "")'
        )
        _cell(ws, r_final_co, c_idx, formula, font=LABEL_FONT, fill=HEADER_FILL, number_format="0.00")
    row += 3

    # ══════════════════════════════════════════════════════════════════
    # TABLE: PO / PSO Attainment
    # ══════════════════════════════════════════════════════════════════
    r_po_title = row
    _cell(ws, r_po_title, 1, "PO & PSO Attainment through COs", font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    row += 1

    r_po_header = row
    _cell(ws, r_po_header, 1, "Program Outcomes / PSOs", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_po_header, 2, "Attainment %", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
    for j, co in enumerate(course_outcomes):
        col_idx = 3 + j
        _cell(ws, r_po_header, col_idx, f"{co.get('code', '')} weight", font=LABEL_FONT, fill=HEADER_FILL)
    row += 1

    all_pos = [*program_outcomes, *program_specific_outcomes]
    first_co_col = get_column_letter(3)
    last_co_col = get_column_letter(2 + len(course_outcomes))

    for po in all_pos:
        r_po = row
        po_code = po.get("code", "")
        _cell(ws, r_po, 1, po_code, font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

        # Mapping strengths in columns 3+
        has_any_strength = False
        for j, co in enumerate(course_outcomes):
            co_code = co.get("code", "")
            raw_s = co_po_mappings.get(co_code, {}).get(po_code)
            s_val = normalize_strength(raw_s) or 0
            if s_val > 0:
                has_any_strength = True
            _cell(ws, r_po, 3 + j, s_val, font=NORMAL_FONT, fill=VALUE_FILL)

        if has_any_strength:
            # SUMPRODUCT(strength, CO %) / SUMPRODUCT(strength, ISNUMBER(CO %))
            po_formula = (
                f'=IFERROR(SUMPRODUCT({first_co_col}{r_po}:{last_co_col}{r_po}, '
                f'${first_co_col}${r_final_co}:${last_co_col}${r_final_co}) / '
                f'SUMPRODUCT({first_co_col}{r_po}:{last_co_col}{r_po}, '
                f'--ISNUMBER(${first_co_col}${r_final_co}:${last_co_col}${r_final_co})), "")'
            )
            _cell(ws, r_po, 2, po_formula, font=LABEL_FONT, fill=VALUE_FILL, number_format="0.00")
        else:
            _cell(ws, r_po, 2, "", font=NORMAL_FONT, fill=VALUE_FILL)
        row += 1

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 30
    for q_entry in q_col_map:
        ws.column_dimensions[q_entry["col_letter"]].width = max(10, len(str(q_entry["max_marks"])) + 6)
    ws.freeze_panes = ws.cell(data_start_row, 3)
