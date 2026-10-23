"""Class Attainment Workbook Generator (T4.2, DEC-29, DEC-84–DEC-90).

Builds the class-level end-of-semester workbook in the layout of the NBA DLD
template with LIVE Excel formulas (no hard-coded calculation results).

Sheets generated:
  1. Course Details: program, course, semester, academic year, instructor.
  2. Mapping (POs+SOs): PO/PSO lists, CO list, CO x PO/PSO grid (H/M/L -> 3/2/1), legend.
  3. Assessment Tools(List): Sr. No., assessment tool, category (the scheme
     table's group, M3.4), marks from scheme.
  4. One "<Assessment>(Details & Grades)" sheet per assessment card:
     - Question table (Sr. No., question text, marks, CO flags)
     - Grades table (SAP ID, Name, question columns, Total =SUM)
     - Max marks row
     - Student rows
     - Under them the DLD question block and CO summary (M2.3b,
       report_generator.write_attainment_blocks): rows "Question No.", "COs",
       "Students passing the Question" =COUNTIF(range, ">="&ROUND(max*Settings!$B$1, 10)),
       "Students attempting the Question" =SUM(its top-level question's
       'Attempted' column on the hidden Workings sheet, M2.3c / M2.4),
       "% Attainment" =IF(attempting=0, "", passing/attempting*100); then the
       name in capitals, "COs" (only the COs the card tests) and
       "Average % Attainment" =IFERROR(AVERAGE(that CO's question % cells), "")
  5. CO Attainment Analysis:
     - Consolidated per-student table linking each student's cells from the Details sheets
       via IFERROR(INDEX(..., MATCH(...)), "")
     - Attempting / passing / % rows with formulas
     - "ICA: all assessments": Assessment | Weight (marks) | one column per CO,
       each card's CO % linked (blank where it does not test the CO), and
       "Weighted average % Attainment" = SUMPRODUCT(weights, values) /
       SUMPRODUCT(weights, --(values<>"")) — the dashboard's class CO %
     - PO/PSO table = SUMPRODUCT(strength, CO %) / SUMPRODUCT(strength, ISNUMBER(CO %))

  Workings (hidden, M2.4): the attempt rule's helper columns, a block per
     card titled with its Details sheet: SAP ID, Absent, Attempted <Qn>, the
     compulsory flags in the row under the header.

  6. Settings: the attainment threshold in one cell (B1, named "Threshold");
     every threshold formula references it (NEW-16). Weights and mapping
     strengths are cells too, never constants inside a formula.

No PSOs in the course policy: the PSO rows / columns are left out and one
line says so (NEW-17). Excludes the two survey sheets.
"""

from __future__ import annotations

import re
from decimal import Decimal
from io import BytesIO
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import quote_sheetname

from modules.attainment.engine import ATTAINMENT_THRESHOLD
from modules.report.report_generator import (
    NO_PSOS_NOTE,
    PCT_FORMAT,
    SUMMARY_FONT,
    SUMMARY_TITLE_FONT,
    TABLE_HEADER_FILL,
    TABLE_HEADER_FONT,
    THRESHOLD_REF,
    _write_settings_sheet,
    attempt_units,
    set_co_rows,
    workings_sheet,
    write_attainment_blocks,
    write_attempt_block,
    write_set_co_table,
    write_set_tag_grid,
)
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

# The consolidated table's blocks, one colour per card in this order, cycling
# (M2.7b): the DLD template's green (Test 1), yellow (Test 2), orange
# (Assignment), blue (Lab work) and grey (Implementation: theme lt2 E7E6E6
# darker 10%)
BLOCK_COLOURS = ("92D050", "FFFF00", "FFC000", "00B0F0", "D0CECE")
BLOCK_FILLS = tuple(PatternFill(start_color=c, end_color=c, fill_type="solid") for c in BLOCK_COLOURS)
# The overall CO table's % cells: the template's accent1 lighter 40%
OVERALL_FILL = PatternFill(start_color="9DC3E6", end_color="9DC3E6", fill_type="solid")
# The template charts' series colours (theme accents 1-6)
CHART_COLOURS = ("5B9BD5", "ED7D31", "A5A5A5", "FFC000", "4472C4", "70AD47")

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

    # 4. Assessment Details & Grades sheets; the attempt rule's helper
    # columns go on one hidden Workings sheet, a block per card (M2.4)
    workings = workings_sheet(wb)
    workings_row = 1
    sheet_info: list[dict] = []
    for asm in assessments_data:
        info = _write_assessment_details_grades(
            wb,
            assessment=asm,
            course_outcomes=course_outcomes,
            threshold=threshold,
            workings=workings,
            workings_row=workings_row,
        )
        workings_row = info["workings_next_row"]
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

    # 6. Settings: the threshold cell every threshold formula references
    _write_settings_sheet(wb, threshold)
    # The hidden Workings sheet last
    wb.move_sheet(workings, offset=len(wb.sheetnames) - 1 - wb.sheetnames.index(workings.title))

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
    if not psos:
        # Where the PSOs would be listed (NEW-17)
        po_last_row += 1
        _cell(ws, po_last_row, 1, NO_PSOS_NOTE, font=NORMAL_FONT, align=LEFT_ALIGN, border=None)

    # Section B: Course Outcomes list (Col A & B below POs)
    co_section_row = po_last_row + 2
    _cell(ws, co_section_row, 1, "Course Outcomes:", font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    for i, co in enumerate(cos, start=co_section_row + 1):
        _cell(ws, i, 1, co.get("code", ""), font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_ALIGN)
        _cell(ws, i, 2, co.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)

    # Section C: Mapping Grid (Starts at Column D)
    map_col_start = 4
    _cell(ws, 2, map_col_start, "Mapping of COs to POs & PSOs" if psos else "Mapping of COs to POs",
          font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_WRAP)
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

    # Category: the scheme table's group heading ("Class Tests", "Term-work"; M3.4)
    headers = ["Sr. No.", "Assessment Tool", "Category", "Marks"]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    for i, item in enumerate(scheme, start=1):
        row = i + 1
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, item.get("tool", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)
        _cell(ws, row, 3, item.get("category", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)
        _cell(ws, row, 4, item.get("marks", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_ALIGN)

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 36
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 24


# ══════════════════════════════════════════════════════════════════
# SHEETS 4+: <Assessment>(Details & Grades)
# ══════════════════════════════════════════════════════════════════

def _write_assessment_details_grades(
    wb: Workbook,
    *,
    assessment: dict,
    course_outcomes: list[dict],
    threshold: Decimal = ATTAINMENT_THRESHOLD,
    workings=None,
    workings_row: int = 1,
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
    questions = assessment.get("questions") or []
    # A marks-only card passes its "Marks" row (with its real max marks); this
    # stand-in is only for a caller that passes no question at all
    if not questions:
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

    # Grades section; several sets (M2.5b): a Set column after the name
    sets = list(assessment.get("sets") or [])
    has_sets = len(sets) > 1
    qc = 4 if has_sets else 3   # the first question column
    n_q = len(questions)
    total_grade_cols = n_q + 1  # questions + Total column
    grades_header_row = row
    ws.merge_cells(start_row=grades_header_row, start_column=qc, end_row=grades_header_row,
                   end_column=qc - 1 + total_grade_cols)
    _cell(ws, grades_header_row, qc, "Grades", font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    id_header_row = row
    _cell(ws, id_header_row, 1, "SAP ID", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, id_header_row, 2, "Name of Student", font=LABEL_FONT, fill=LABEL_FILL)
    if has_sets:
        _cell(ws, id_header_row, 3, "Set", font=LABEL_FONT, fill=LABEL_FILL)
    q_col_letters: list[str] = []
    for j, q in enumerate(questions):
        col_idx = qc + j
        _cell(ws, id_header_row, col_idx, q.get("label", f"Q{j+1}"), font=LABEL_FONT, fill=LABEL_FILL)
        q_col_letters.append(get_column_letter(col_idx))
    total_col_idx = qc + n_q
    total_col_letter = get_column_letter(total_col_idx)
    _cell(ws, id_header_row, total_col_idx, "Total", font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    max_marks_row = row
    _cell(ws, max_marks_row, 1, "", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, max_marks_row, 2, "Max Marks", font=LABEL_FONT, fill=LABEL_FILL)
    for j, q in enumerate(questions):
        _cell(ws, max_marks_row, qc + j, float(q.get("max_marks", 0)), font=NORMAL_FONT, fill=LABEL_FILL)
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
        if has_sets:
            _cell(ws, r, 3, student.get("set_label") or "", font=NORMAL_FONT, fill=VALUE_FILL)
        marks_dict = student.get("marks", {})
        for j, q in enumerate(questions):
            col_idx = qc + j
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
            _cell(ws, data_start_row, qc + j, "", font=NORMAL_FONT, fill=VALUE_FILL)
        data_end_row = data_start_row

    # The attempt rule (M2.3c) on the hidden Workings sheet (M2.4): a block
    # titled with the card's sheet, one row per student of this grid
    if workings is None:
        workings = workings_sheet(wb)
    attempt_ranges = write_attempt_block(
        workings, questions=questions, marks_sheet=sheet_title, mark_cols=[qc + j for j in range(n_q)],
        sap_col=1, first_mark_row=data_start_row, student_count=len(students),
        title=sheet_title, header_row=workings_row + 1, flag_row=workings_row + 2, first_row=workings_row + 3,
    )
    workings_next_row = workings_row + 3 + max(len(students), 1) + 1

    # Several sets (M2.5b): each set's CO tags and the per-set table, to the
    # right of the attempt columns, in this card's block
    co_cells = None
    if has_sets:
        set_tags = assessment.get("set_tags") or {}
        set_cos = [co.get("code", "") for co in cos
                   if any(co.get("code", "") in codes for tags in set_tags.values() for codes in tags)]
        left = 3 + len(attempt_units(questions)) + 1
        tag_cell = write_set_tag_grid(workings, top_row=workings_row + 1, left_col=left, questions=questions,
                                      sets=sets, set_tags=set_tags, co_codes=set_cos)
        table_top = workings_row + 1 + len(sets) * len(set_cos) + 2
        set_letter = "C"
        co_cells = write_set_co_table(
            workings, top_row=table_top, left_col=left, questions=questions, sets=sets, set_tags=set_tags,
            tag_cell=tag_cell,
            set_range=f"{quote_sheetname(sheet_title)}!${set_letter}${data_start_row}:${set_letter}${data_end_row}",
            marks_ranges=[f"{quote_sheetname(sheet_title)}!${c}${data_start_row}:${c}${data_end_row}" for c in q_col_letters],
            max_refs=[f"{quote_sheetname(sheet_title)}!${c}${max_marks_row}" for c in q_col_letters],
            attempt_ranges=attempt_ranges,
        )
        rows_used = len(set_co_rows(questions, sets, set_tags))
        workings_next_row = max(workings_next_row, table_top + 2 + rows_used + 1)

    # The DLD question block and CO summary (M2.3b), under the grid: one
    # column per question, formulas over this sheet's marks; the CO summary
    # shows only the COs this assessment tests
    tested = {code for q in questions for code in (q.get("co_codes") or [])}
    if co_cells is not None:
        tested |= set(co_cells)
    tested_cos = [co.get("code", "") for co in cos if co.get("code", "") in tested]
    def set_average(co: str, pct_cells: list[str], pct_range: str) -> str:
        # Several sets (M2.5b): the average of the CO's per-set rows on Workings
        return f'=IFERROR(AVERAGE({",".join(co_cells.get(co) or [])}),"")'

    co_formula = set_average if co_cells is not None else None
    block = write_attainment_blocks(
        ws,
        top_row=data_end_row + 2,
        title=name,
        questions=questions,
        co_codes=tested_cos,
        marks_ranges=[f"${c}${data_start_row}:${c}${data_end_row}" for c in q_col_letters],
        max_refs=[f"${c}${max_marks_row}" for c in q_col_letters],
        attempt_ranges=attempt_ranges,
        co_formula=co_formula,
    )

    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 36
    for j in range(n_q):
        ws.column_dimensions[q_col_letters[j]].width = max(10, len(questions[j].get("label", "")) + 3)
    ws.column_dimensions[total_col_letter].width = 12
    # Only the assessment name and the question table's header stay put: a
    # freeze below the question list was taller than the window, so the
    # sheet could not scroll (NEW-26)
    ws.freeze_panes = "A3"

    return {
        "assessment_id": assessment.get("id"),
        "name": name,
        "sheet_title": sheet_title,
        "questions": questions,
        "q_col_letters": q_col_letters,
        "data_start_row": data_start_row,
        "data_end_row": data_end_row,
        "r_pct": block["pct_row"],
        "co_cell_refs": block["co_cells"],
        "workings_next_row": workings_next_row,
    }


# ══════════════════════════════════════════════════════════════════
# SHEET 5: CO Attainment Analysis (Consolidated Sheet)
# ══════════════════════════════════════════════════════════════════

def _chart_look(chart: BarChart) -> None:
    """The template charts' look: 15 x 8 cm, axes shown, no gridline clutter
    beyond the value axis (M2.7b)."""
    chart.width = 15
    chart.height = 8
    chart.style = 2
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.gapWidth = 150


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
    block = 0

    for asm, s_info in zip(assessments, sheet_info):
        qs = s_info["questions"]
        n_q = len(qs)
        if n_q == 0:
            continue
        # Each card's block of columns in its own colour (M2.7b)
        block_fill = BLOCK_FILLS[block % len(BLOCK_FILLS)]
        block += 1
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + n_q - 1)
        # The merged header shows its top-left cell's fill across the block
        _cell(ws, 1, col, asm.get("name", ""), font=LABEL_FONT, fill=block_fill)

        for j, q in enumerate(qs):
            cur_col = col + j
            co_tags = ", ".join(q.get("co_codes") or [])
            _cell(ws, 2, cur_col, co_tags, font=NORMAL_FONT, fill=block_fill)
            _cell(ws, 3, cur_col, float(q.get("max_marks", 0)), font=NORMAL_FONT, fill=block_fill)
            _cell(ws, 4, cur_col, q.get("label", f"Q{j+1}"), font=LABEL_FONT, fill=block_fill)
            q_col_map.append({
                "fill": block_fill,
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
            _cell(ws, r, q_entry["col_idx"], formula, font=NORMAL_FONT, fill=q_entry["fill"])

    data_end_row = data_start_row + max(len(all_students), 1) - 1
    if not all_students:
        _cell(ws, data_start_row, 1, "", font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, data_start_row, 2, "", font=NORMAL_FONT, fill=VALUE_FILL)
        for q_entry in q_col_map:
            _cell(ws, data_start_row, q_entry["col_idx"], "", font=NORMAL_FONT, fill=q_entry["fill"])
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
    for q_entry in q_col_map:
        c_let = q_entry["col_letter"]
        rng = f"{c_let}{data_start_row}:{c_let}{data_end_row}"
        _cell(
            ws,
            r_passing,
            q_entry["col_idx"],
            f'=COUNTIF({rng},">="&ROUND({c_let}$3*{THRESHOLD_REF},10))',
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
            number_format=PCT_FORMAT,
        )
    row += 3

    # ══════════════════════════════════════════════════════════════════
    # TABLE: ICA: all assessments (M2.3b) — one row per card (TEE and ICA
    # totals never have one) linking its CO %, blank where the card does not
    # test the CO; the weighted average leaves those out, as the engine does
    # ══════════════════════════════════════════════════════════════════
    r_direct_title = row
    _cell(ws, r_direct_title, 1, "ICA: all assessments", font=SUMMARY_TITLE_FONT, align=LEFT_ALIGN, border=None)
    row += 1

    r_direct_header = row
    _cell(ws, r_direct_header, 1, "Assessment", font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_direct_header, 2, "Weight (marks)", font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL, align=LEFT_ALIGN)
    co_col_indices: dict[str, int] = {}
    for j, co in enumerate(course_outcomes):
        col_idx = 3 + j
        co_code = co.get("code", "")
        _cell(ws, r_direct_header, col_idx, co_code, font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL)
        co_col_indices[co_code] = col_idx
    row += 1

    r_asm_start = row
    for asm, s_info in zip(assessments, sheet_info):
        r_asm = row
        _cell(ws, r_asm, 1, asm.get("name", ""), font=SUMMARY_FONT, align=LEFT_WRAP)
        # The card's marks in the course policy scheme (fallback: its max marks), a cell
        _cell(ws, r_asm, 2, float(asm.get("weight") or 0), font=SUMMARY_FONT)

        s_title = quote_sheetname(s_info["sheet_title"])
        for co in course_outcomes:
            co_code = co.get("code", "")
            c_idx = co_col_indices[co_code]
            cell_ref = s_info["co_cell_refs"].get(co_code)
            if cell_ref:
                # Link to the card's Average % Attainment cell
                _cell(ws, r_asm, c_idx, f"={s_title}!{cell_ref}", font=SUMMARY_FONT, number_format=PCT_FORMAT)
            else:
                # Not tested by this card: left blank, so not in the average
                _cell(ws, r_asm, c_idx, None, font=SUMMARY_FONT)
        row += 1

    r_asm_end = row - 1 if row > r_asm_start else r_asm_start

    # Weighted average over the cards that test the CO (have a value)
    r_final_co = row
    _cell(ws, r_final_co, 1, "Weighted average % Attainment", font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL,
          align=LEFT_WRAP)
    _cell(ws, r_final_co, 2, "", font=NORMAL_FONT, fill=TABLE_HEADER_FILL)

    weights = f"$B${r_asm_start}:$B${r_asm_end}"
    for co in course_outcomes:
        co_code = co.get("code", "")
        c_idx = co_col_indices[co_code]
        c_let = get_column_letter(c_idx)
        values = f"{c_let}${r_asm_start}:{c_let}${r_asm_end}"
        formula = f'=IFERROR(SUMPRODUCT({weights},{values})/SUMPRODUCT({weights},--({values}<>"")),"")'
        _cell(ws, r_final_co, c_idx, formula, font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL, number_format=PCT_FORMAT)
    row += 3

    # ══════════════════════════════════════════════════════════════════
    # TABLE: PO / PSO Attainment
    # ══════════════════════════════════════════════════════════════════
    r_po_title = row
    has_psos = bool(program_specific_outcomes)
    _cell(ws, r_po_title, 1, "PO & PSO Attainment through COs" if has_psos else "PO Attainment through COs",
          font=SECTION_FONT, align=LEFT_ALIGN, border=None)
    row += 1

    r_po_header = row
    _cell(ws, r_po_header, 1, "Program Outcomes / PSOs" if has_psos else "Program Outcomes",
          font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_ALIGN)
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

        # Mapping strengths in columns 3+ (cells, so an edit flows into the %)
        for j, co in enumerate(course_outcomes):
            co_code = co.get("code", "")
            raw_s = co_po_mappings.get(co_code, {}).get(po_code)
            s_val = normalize_strength(raw_s) or 0
            _cell(ws, r_po, 3 + j, s_val, font=NORMAL_FONT, fill=VALUE_FILL)

        # SUMPRODUCT(strength, CO %) / SUMPRODUCT(strength, ISNUMBER(CO %));
        # unmapped (every strength 0) -> blank, as the engine's None
        po_formula = (
            f'=IFERROR(SUMPRODUCT({first_co_col}{r_po}:{last_co_col}{r_po}, '
            f'${first_co_col}${r_final_co}:${last_co_col}${r_final_co}) / '
            f'SUMPRODUCT({first_co_col}{r_po}:{last_co_col}{r_po}, '
            f'--ISNUMBER(${first_co_col}${r_final_co}:${last_co_col}${r_final_co})), "")'
        )
        _cell(ws, r_po, 2, po_formula, font=LABEL_FONT, fill=VALUE_FILL, number_format=PCT_FORMAT)
        row += 1

    if not has_psos:
        # Where the PSO rows would be (NEW-17)
        _cell(ws, row, 1, NO_PSOS_NOTE, font=NORMAL_FONT, align=LEFT_ALIGN, border=None)
        row += 1

    # ══════════════════════════════════════════════════════════════════
    # TABLE: overall CO attainment + 2 charts (M2.7b), after the last
    # table so nothing above moves: CO | its "Weighted average % Attainment"
    # cell of the ICA table (a formula; blank when no card tests the CO)
    # ══════════════════════════════════════════════════════════════════
    row += 2
    r_overall_header = row
    _cell(ws, r_overall_header, 1, "Course Outcome", font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL, align=LEFT_ALIGN)
    _cell(ws, r_overall_header, 2, "CO Attainment %", font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL)
    row += 1
    r_overall_first = row
    for co in course_outcomes:
        co_code = co.get("code", "")
        c_let = get_column_letter(co_col_indices[co_code])
        _cell(ws, row, 1, co_code, font=NORMAL_FONT, align=LEFT_ALIGN)
        _cell(ws, row, 2, f"={c_let}${r_final_co}", font=NORMAL_FONT,
              fill=OVERALL_FILL, number_format=PCT_FORMAT)
        row += 1
    r_overall_last = max(row - 1, r_overall_first)

    if course_outcomes:
        # Chart 1: the overall CO % (live references), right of the table
        overall = BarChart()
        overall.type = "col"
        overall.title = "CO Attainment"
        overall.y_axis.scaling.min = 0
        overall.y_axis.scaling.max = 100
        overall.y_axis.title = "% Attainment"
        overall.legend = None
        overall.add_data(Reference(ws, min_col=2, min_row=r_overall_first, max_row=r_overall_last))
        overall.set_categories(Reference(ws, min_col=1, min_row=r_overall_first, max_row=r_overall_last))
        overall.series[0].graphicalProperties.solidFill = CHART_COLOURS[0]
        overall.series[0].graphicalProperties.line.solidFill = CHART_COLOURS[0]
        _chart_look(overall)
        ws.add_chart(overall, f"D{r_overall_header}")

        # Chart 2: each card's CO % from the ICA table, one series per CO, below chart 1
        direct = BarChart()
        direct.type = "col"
        direct.grouping = "clustered"
        direct.title = "CO Attainment through Direct Access Tool"
        direct.y_axis.scaling.min = 0
        direct.y_axis.scaling.max = 120
        direct.y_axis.title = "% Attainment"
        direct.legend.position = "b"
        last_co_idx = 2 + len(course_outcomes)
        direct.add_data(
            Reference(ws, min_col=3, max_col=last_co_idx, min_row=r_direct_header, max_row=r_asm_end),
            titles_from_data=True,
        )
        direct.set_categories(Reference(ws, min_col=1, min_row=r_asm_start, max_row=r_asm_end))
        for k, series in enumerate(direct.series):
            colour = CHART_COLOURS[k % len(CHART_COLOURS)]
            series.graphicalProperties.solidFill = colour
            series.graphicalProperties.line.solidFill = colour
        _chart_look(direct)
        ws.add_chart(direct, f"D{r_overall_header + 17}")

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 30
    for q_entry in q_col_map:
        ws.column_dimensions[q_entry["col_letter"]].width = max(10, len(str(q_entry["max_marks"])) + 6)
    ws.freeze_panes = ws.cell(data_start_row, 3)
