"""
Report Generator — builds the full NBA data-collection workbook using openpyxl.

Rebuilt this session to match NBA_Data_Collection_Template_DLD_DJ.xlsx exactly
(see NBA_WORKBOOK_SCOPE_ADDENDUM.md for the full sheet-by-sheet source mapping
and the decisions behind this rebuild).

Sheet order (fixed, matches the real template):
  1.  Course Details
  2.  Mapping (POs+SOs)
  3.  Assessment Tools(List)
  4.  Class Test-1(Details & Grades)
  5.  Class Test-2(Details & Grades)
  6.  Lab Evaluation(Details&Grades)
  7.  Assignments (Details & Grades)
  8.  Mini Project (Details & Grades)
  9.  Class Participation
  10. CO Attainment Analysis
  11. Survey Questions Mapping to COs
  12. Course feedback survey analysis

DESIGN NOTE — populated vs. templated-empty sheets:
Sheets 4-5 (Class Test) are populated from real `qp` + `marks` output, since
those pipelines exist. Sheets 6-9 and 11-12 are written as correctly-shaped
EMPTY templates (headers, mapping legend, formatting) with zero data rows,
because their extraction pipelines don't exist yet (see scope addendum §3).
Passing `assessment_data=None` for any of these always produces the empty
template — this is intentional, not a fallback/error path.

ASSUMPTIONS ON CP FIELD NAMES (verify against real cp_schema.py before wiring
real data — this repo's actual cp_schema.py wasn't available while writing
this file):
  cp_parsed = {
      "metadata": {
          "program_name": str, "course_name": str, "semester": str,
          "academic_year": str, "instructor": str,
          "theory_hours_per_week": str, "lab_hours_per_week": str,
          "tutorial_hours_per_week": str,
      },
      "course_outcomes": [{"co_id": "CO-1", "description": "..."}],
      "program_outcomes": [{"po_id": "PO-1", "description": "..."}],
      "student_outcomes": [{"so_id": "SO-1", "description": "..."}],   # NEW, not yet built — see scope addendum §2.4
      "co_po_mapping": {"CO-1": {"PO-1": "H", "PSO-1": "L", ...}},      # letters H/M/L, not 1/2/3
      "co_so_mapping": {"CO-1": {"SO-1": "H", ...}},                   # NEW, not yet built
      "assessment_scheme": [{"tool": "Class Test-1", "marks": "20 (Scaled down to 10)"}],
  }
If the real cp module uses different keys, adjust the `.get()` calls in
`_write_course_details` / `_write_mapping_sheet` / `_write_assessment_tools_list`
— nothing else needs to change.
"""

from dataclasses import dataclass, field
from decimal import Decimal
import re
from io import BytesIO
from typing import Optional, Union, Any

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import quote_sheetname
from openpyxl.chart import BarChart, Reference

from services.file_utils import normalize_strength


# ══════════════════════════════════════════════════════════════════
# ReportContext Dataclass (B-08)
# ══════════════════════════════════════════════════════════════════

@dataclass
class ReportOutcome:
    code: str
    description: str = ""


@dataclass
class ReportContext:
    program_name: str = ""
    course_name: str = ""
    course_code: str = ""
    semester: str = ""
    academic_year: str = ""
    instructor: str = ""
    theory_hours_per_week: str = ""
    lab_hours_per_week: str = ""
    tutorial_hours_per_week: str = ""
    course_outcomes: list[ReportOutcome] = field(default_factory=list)
    program_outcomes: list[ReportOutcome] = field(default_factory=list)
    program_specific_outcomes: list[ReportOutcome] = field(default_factory=list)
    student_outcomes: list[ReportOutcome] = field(default_factory=list)
    co_po_mapping: dict[str, dict[str, Any]] = field(default_factory=dict)
    co_so_mapping: dict[str, dict[str, Any]] = field(default_factory=dict)
    assessment_scheme: list[dict] = field(default_factory=list)


# ══════════════════════════════════════════════════════════════════
# Style constants
# ══════════════════════════════════════════════════════════════════

FONT_NAME = "Calibri"

HEADER_FONT = Font(name=FONT_NAME, bold=True, size=11, color="000000")
LABEL_FONT = Font(name=FONT_NAME, bold=True, size=11)
NORMAL_FONT = Font(name=FONT_NAME, size=11)
SECTION_FONT = Font(name=FONT_NAME, bold=True, size=12, color="2F5496")

LABEL_FILL = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")   # green label cells
VALUE_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")   # yellow value cells
HEADER_FILL = PatternFill(start_color="D9EAD3", end_color="D9EAD3", fill_type="solid")

# CO-PO / CO-SO mapping strength legend fills
LOW_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")     # Yellow = Low
MED_FILL = PatternFill(start_color="548235", end_color="548235", fill_type="solid")     # Green = Medium
HIGH_FILL = PatternFill(start_color="9DC3E6", end_color="9DC3E6", fill_type="solid")    # Blue = High

THIN = Side(style="thin")
THIN_BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center")
LEFT_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)

# Empty-template placeholder text
NO_DATA_NOTE = "No data yet — this sheet is a structural template. Rows populate once this assessment type's extraction pipeline is built."


def _num_sort_key(id_str: str) -> int:
    m = re.search(r"\d+", str(id_str))
    return int(m.group()) if m else 0


def _cell(ws, row, col, value=None, font=NORMAL_FONT, fill=None, align=CENTER, border=THIN_BORDER, number_format=None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = font
    c.alignment = align
    c.border = border
    if fill:
        c.fill = fill
    if number_format:
        c.number_format = number_format
    return c


_STRENGTH_INT_TO_FILL = {1: LOW_FILL, 2: MED_FILL, 3: HIGH_FILL}
_STRENGTH_INT_TO_LETTER = {1: "L", 2: "M", 3: "H"}


def _strength_fill(value):
    strength = normalize_strength(value)
    if strength is None:
        return None
    return _STRENGTH_INT_TO_FILL[strength]


def _strength_letter(value):
    strength = normalize_strength(value)
    if strength is None:
        return ""
    return _STRENGTH_INT_TO_LETTER.get(strength, "")


# ══════════════════════════════════════════════════════════════════
# SHEET 1: Course Details
# ══════════════════════════════════════════════════════════════════

def _write_course_details(wb: Workbook, context: Optional[Union[ReportContext, dict]]):
    ws = wb.active
    ws.title = "Course Details"
    
    if isinstance(context, ReportContext):
        program_name = context.program_name
        course_name = context.course_name
        semester = context.semester
        academic_year = context.academic_year
        instructor = context.instructor
        theory_hours = context.theory_hours_per_week
        lab_hours = context.lab_hours_per_week
        tutorial_hours = context.tutorial_hours_per_week
    elif isinstance(context, dict):
        meta = context.get("metadata", {})
        program_name = meta.get("program_name") or meta.get("program") or context.get("program_name") or ""
        course_name = meta.get("course_name") or context.get("course_name") or ""
        semester = meta.get("semester") or context.get("semester") or ""
        academic_year = meta.get("academic_year") or context.get("academic_year") or ""
        instructor = meta.get("instructor") or context.get("instructor") or ""
        theory_hours = meta.get("theory_hours_per_week") or context.get("theory_hours_per_week") or ""
        lab_hours = meta.get("lab_hours_per_week") or context.get("lab_hours_per_week") or ""
        tutorial_hours = meta.get("tutorial_hours_per_week") or context.get("tutorial_hours_per_week") or ""
    else:
        program_name = course_name = semester = academic_year = instructor = ""
        theory_hours = lab_hours = tutorial_hours = ""

    rows = [
        ("Program Name:", program_name),
        ("Course Name:", course_name),
        ("Semester:", semester),
        ("Academic Year:", academic_year),
        ("Course Instructor:", instructor),
        (None, None),
        ("Theory Hours per week", theory_hours),
        ("Lab Hours per week", lab_hours),
        ("Tutorial Hours per week", tutorial_hours),
    ]

    for i, (label, value) in enumerate(rows, start=1):
        if label is None:
            continue
        _cell(ws, i, 1, label, font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left", vertical="center"))
        _cell(ws, i, 2, value, font=NORMAL_FONT, fill=VALUE_FILL)

    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 24


# ══════════════════════════════════════════════════════════════════
# SHEET 2: Mapping (POs+SOs)
# ══════════════════════════════════════════════════════════════════

def _write_mapping_sheet(wb: Workbook, context: Optional[Union[ReportContext, dict]]):
    ws = wb.create_sheet(title="Mapping (POs+SOs)")

    if isinstance(context, ReportContext):
        sos = [{"so_id": s.code, "description": s.description} for s in context.student_outcomes]
        pos = [{"po_id": p.code, "description": p.description} for p in (context.program_outcomes + context.program_specific_outcomes)]
        cos = [{"co_id": c.code, "description": c.description} for c in context.course_outcomes]
        co_so_mapping = context.co_so_mapping
        co_po_mapping = context.co_po_mapping
    elif isinstance(context, dict):
        sos_raw = context.get("student_outcomes", [])
        sos = [{"so_id": s.get("so_id") or s.get("code") or s.get("id", ""), "description": s.get("description", "")} for s in sos_raw]
        pos_raw = context.get("program_outcomes", []) + context.get("program_specific_outcomes", [])
        pos = [{"po_id": p.get("po_id") or p.get("code") or p.get("id", ""), "description": p.get("description", "")} for p in pos_raw]
        cos_raw = context.get("course_outcomes", [])
        cos = [{"co_id": c.get("co_id") or c.get("code") or c.get("id", ""), "description": c.get("description", "")} for c in cos_raw]
        co_so_mapping = context.get("co_so_mapping", {})
        co_po_mapping = context.get("co_po_mapping", {})
    else:
        sos, pos, cos = [], [], []
        co_so_mapping, co_po_mapping = {}, {}

    cos = sorted(cos, key=lambda c: _num_sort_key(c.get("co_id", "")))

    # ── Section A: Student Outcomes list (top-left) ──
    _cell(ws, 1, 1, "Student Outcomes:", font=SECTION_FONT, align=Alignment(horizontal="left"), border=None)
    for i, so in enumerate(sos, start=2):
        _cell(ws, i, 1, so.get("so_id", ""), font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
        _cell(ws, i, 2, so.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
    so_last_row = 1 + max(len(sos), 1)

    # ── Section B: Mapping of SOs (top-right) ──
    so_ids = [so.get("so_id", "") for so in sos]
    co_ids = [co.get("co_id", "") for co in cos]
    map_col_start = 4  # column D
    _cell(ws, 2, map_col_start, "Mapping of SOs", font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
    for j, so_id in enumerate(so_ids):
        _cell(ws, 2, map_col_start + 1 + j, so_id, font=HEADER_FONT, fill=HEADER_FILL)
    for i, co_id in enumerate(co_ids, start=3):
        _cell(ws, i, map_col_start, co_id, font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
        row_map = co_so_mapping.get(co_id, {}) if isinstance(co_so_mapping, dict) else {}
        for j, so_id in enumerate(so_ids):
            val = row_map.get(so_id, "")
            c = _cell(ws, i, map_col_start + 1 + j, _strength_letter(val), font=NORMAL_FONT, fill=VALUE_FILL)
            f = _strength_fill(val)
            if f:
                c.fill = f

    # ── Section C: Program Outcomes list (below SOs) ──
    po_section_row = so_last_row + 2
    _cell(ws, po_section_row, 1, "Program Outcomes:", font=SECTION_FONT, align=Alignment(horizontal="left"), border=None)
    po_start_row = po_section_row + 1
    for i, po in enumerate(pos):
        row = po_start_row + i
        _cell(ws, row, 1, po.get("po_id", ""), font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
        _cell(ws, row, 2, po.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
    po_last_row = po_start_row + max(len(pos), 1) - 1

    # ── Section D: Mapping of COs to POs & PSOs (right of PO list, aligned with header) ──
    po_ids = [po.get("po_id", "") for po in pos]
    map2_header_row = po_start_row
    _cell(ws, map2_header_row, map_col_start, "Mapping of COs to\nPOs & PSOs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_WRAP)
    for j, po_id in enumerate(po_ids):
        _cell(ws, map2_header_row, map_col_start + 1 + j, po_id, font=HEADER_FONT, fill=HEADER_FILL)
    for i, co_id in enumerate(co_ids):
        row = map2_header_row + 1 + i
        _cell(ws, row, map_col_start, co_id, font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
        row_map = co_po_mapping.get(co_id, {}) if isinstance(co_po_mapping, dict) else {}
        for j, po_id in enumerate(po_ids):
            val = row_map.get(po_id, "")
            c = _cell(ws, row, map_col_start + 1 + j, _strength_letter(val), font=NORMAL_FONT, fill=VALUE_FILL)
            f = _strength_fill(val)
            if f:
                c.fill = f

    legend_row = map2_header_row + 1 + len(co_ids) + 1
    _cell(ws, legend_row, map_col_start, "Yellow-Low (1), Green-Medium (2), Blue-High (3) Mapping", font=NORMAL_FONT, border=None, align=Alignment(horizontal="left"))

    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 60
    ws.column_dimensions["C"].width = 3
    for col_idx in range(map_col_start, map_col_start + 1 + max(len(so_ids), len(po_ids), 1)):
        ws.column_dimensions[get_column_letter(col_idx)].width = 10


# ══════════════════════════════════════════════════════════════════
# SHEET 3: Assessment Tools(List)
# ══════════════════════════════════════════════════════════════════

def _write_assessment_tools_list(wb: Workbook, context: Optional[Union[ReportContext, dict]]):
    ws = wb.create_sheet(title="Assessment Tools(List)")
    if isinstance(context, ReportContext):
        scheme = context.assessment_scheme
    elif isinstance(context, dict):
        scheme = context.get("assessment_scheme", [])
    else:
        scheme = []

    headers = ["Sr. No.", "Assessment Tool", "Marks"]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    for i, item in enumerate(scheme, start=1):
        row = i + 1
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, item.get("tool", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        _cell(ws, row, 3, item.get("marks", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))

    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 40
    ws.column_dimensions["C"].width = 26


# ══════════════════════════════════════════════════════════════════
# SHEETS 4-9: generic "Details & Grades" assessment sheet builder
# ══════════════════════════════════════════════════════════════════
#
# Shared shape across Class Test-1/2, Lab Evaluation, Assignments, Mini
# Project, and Class Participation:
#   Row 1: "Assesment Name:" | <name> ... | "Mapping" (spans CO columns)
#   Row 2: Sr.No | Topic/Question | Marks | CO-1 | CO-2 | ... (header)
#   Rows:  topic data with H/M/L per CO
#   (blank row)
#   "Grades" section header
#   Header row: SAP ID | Name of Student | <grade columns...>
#   Max Marks row
#   Student rows
#
# `grade_columns` lets each sheet type describe its own grading grid shape
# (Class Test has subtotal groups; Lab/Assignment/MiniProject/ClassPart do
# not) without needing a different function per assessment type.
#
# grade_columns: list of dicts, each one of:
#   {"type": "mark", "label": "1a", "max": 2}
#   {"type": "subtotal", "label": "Total (8)", "source_labels": ["1a","1b","1c","1d"], "max": 8}
#   {"type": "grand_total", "label": "TOTAL(20)", "source_labels": [...]}
# ══════════════════════════════════════════════════════════════════

def _write_assessment_details_grades(
    wb: Workbook,
    sheet_title: str,
    assessment_name: str,
    co_labels: list[str],
    topics: Optional[list[dict]],
    grade_columns: Optional[list[dict]],
    students: Optional[list[dict]],
    id_column_label: str = "SAP ID",
):
    """
    Builds one assessment "Details & Grades" sheet.

    topics: [{"text": "...", "marks": "8 (2M x 4)", "co_marks": {"CO-1": "H", "CO-2": "H"}}, ...]
            Pass None or [] for an empty template.
    grade_columns: see module docstring. Pass None for an empty template
                   (still writes the Grades section headers, zero columns).
    students: [{"id": "70022100431", "name": "RAVI PATEL", "marks": {"1a": 2, "1b": 2, ...}}, ...]
              Pass None or [] for an empty template (zero data rows).
    """
    ws = wb.create_sheet(title=sheet_title)
    topics = topics or []
    grade_columns = grade_columns or []
    students = students or []

    n_co = len(co_labels)

    # ── Header block: Assessment Name + Mapping ──
    _cell(ws, 1, 1, "Assesment Name:", font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
    ws.merge_cells(start_row=1, start_column=2, end_row=1, end_column=3)
    _cell(ws, 1, 2, assessment_name, font=LABEL_FONT, fill=VALUE_FILL)
    if n_co:
        ws.merge_cells(start_row=1, start_column=4, end_row=1, end_column=3 + n_co)
    _cell(ws, 1, 4, "Mapping", font=LABEL_FONT, fill=LABEL_FILL)

    # ── Topic table header ──
    _cell(ws, 2, 1, "Sr. No.", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, 2, 2, "Assessment Topic / Question", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, 2, 3, "Marks", font=LABEL_FONT, fill=LABEL_FILL)
    for j, co in enumerate(co_labels):
        _cell(ws, 2, 4 + j, co, font=LABEL_FONT, fill=LABEL_FILL)

    row = 3
    for i, topic in enumerate(topics, start=1):
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, topic.get("text", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
        _cell(ws, row, 3, topic.get("marks", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        co_marks = topic.get("co_marks", {})
        for j, co in enumerate(co_labels):
            val = co_marks.get(co, "")
            c = _cell(ws, row, 4 + j, val, font=NORMAL_FONT, fill=VALUE_FILL)
            f = _strength_fill(val)
            if f:
                c.fill = f
        row += 1

    if not topics:
        _cell(ws, row, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)
        row += 1

    row += 1  # blank spacer row

    # ── Grades section ──
    grades_header_row = row
    n_grade_cols = len(grade_columns)
    if n_grade_cols:
        ws.merge_cells(start_row=grades_header_row, start_column=3, end_row=grades_header_row, end_column=2 + n_grade_cols)
    _cell(ws, grades_header_row, 3, "Grades", font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    id_header_row = row
    _cell(ws, id_header_row, 1, id_column_label, font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, id_header_row, 2, "Name of Student", font=LABEL_FONT, fill=LABEL_FILL)
    for j, col in enumerate(grade_columns):
        _cell(ws, id_header_row, 3 + j, col["label"], font=LABEL_FONT, fill=LABEL_FILL)
    row += 1

    max_marks_row = row
    _cell(ws, max_marks_row, 1, "", font=NORMAL_FONT, fill=LABEL_FILL)
    _cell(ws, max_marks_row, 2, "Max Marks", font=LABEL_FONT, fill=LABEL_FILL)
    for j, col in enumerate(grade_columns):
        _cell(ws, max_marks_row, 3 + j, col.get("max", ""), font=NORMAL_FONT, fill=LABEL_FILL)
    row += 1

    data_start_row = row
    col_label_to_idx = {col["label"]: 3 + j for j, col in enumerate(grade_columns)}

    for s_i, student in enumerate(students):
        r = data_start_row + s_i
        _cell(ws, r, 1, student.get("id", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, r, 2, student.get("name", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        marks = student.get("marks", {})
        for col in grade_columns:
            col_idx = col_label_to_idx[col["label"]]
            if col["type"] == "mark":
                _cell(ws, r, col_idx, marks.get(col["label"]), font=NORMAL_FONT, fill=VALUE_FILL)
            elif col["type"] in ("subtotal", "grand_total"):
                source_cols = [get_column_letter(col_label_to_idx[lbl]) for lbl in col["source_labels"] if lbl in col_label_to_idx]
                if source_cols:
                    formula = "=" + "+".join(f"{c}{r}" for c in source_cols)
                    _cell(ws, r, col_idx, formula, font=NORMAL_FONT, fill=VALUE_FILL)

    if not students:
        _cell(ws, data_start_row, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)

    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 40
    for j in range(n_grade_cols):
        ws.column_dimensions[get_column_letter(3 + j)].width = 10


# ══════════════════════════════════════════════════════════════════
# SHEET 10: CO Attainment Analysis
# ══════════════════════════════════════════════════════════════════
#
# Combines every assessment sheet's grades, per student, using INDEX/MATCH
# lookups by student ID (robust to different row order / different roster
# per sheet — does not assume identical row alignment across sheets).
# ══════════════════════════════════════════════════════════════════

def _write_co_attainment_analysis(wb: Workbook, roster: list[dict], groups: list[dict]):
    """
    roster: [{"id": "70022100431", "name": "RAVI PATEL"}, ...] — the master
            student list for this sheet's rows. Should be the union of all
            assessment sheets' rosters; building that union is the caller's
            job (kept out of this function so it stays a pure sheet-writer).

    groups: [
        {
            "sheet_name": "Class Test-1(Details & Grades)",
            "group_label": "Test1",
            "id_column": "A",
            "columns": [
                {"label": "Q1", "source_col": "F", "co_map": "CO1,CO2", "max": 8},
                ...
            ],
        },
        ...
    ]
    Each column's values are pulled live via INDEX/MATCH against the named
    sheet — nothing is copied/hardcoded, so this sheet stays correct if the
    source sheets' data changes.
    """
    ws = wb.create_sheet(title="CO Attainment Analysis")

    _cell(ws, 1, 1, "Mapping to\nCOs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_WRAP)
    _cell(ws, 4, 1, "SAP ID.", font=LABEL_FONT, fill=LABEL_FILL)

    col = 2
    for group in groups:
        n_cols = len(group["columns"])
        if n_cols:
            ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + n_cols - 1)
        _cell(ws, 1, col, group["group_label"], font=LABEL_FONT, fill=LABEL_FILL)
        for j, gcol in enumerate(group["columns"]):
            _cell(ws, 2, col + j, gcol.get("co_map", ""), font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, 3, col + j, gcol.get("max", ""), font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, 4, col + j, gcol["label"], font=LABEL_FONT, fill=LABEL_FILL)
        col += n_cols

    data_start_row = 5
    for r_i, student in enumerate(roster):
        r = data_start_row + r_i
        _cell(ws, r, 1, student.get("id", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        c = 2
        for group in groups:
            sheet_ref = quote_sheetname(group["sheet_name"])
            id_col = group["id_column"]
            for gcol in group["columns"]:
                src_col = gcol["source_col"]
                formula = (
                    f'=IFERROR(INDEX({sheet_ref}!${src_col}$5:${src_col}$500,'
                    f'MATCH($A{r},{sheet_ref}!${id_col}$5:${id_col}$500,0)),"")'
                )
                _cell(ws, r, c, formula, font=NORMAL_FONT, fill=VALUE_FILL)
                c += 1

    if not roster:
        _cell(ws, data_start_row, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)

    ws.column_dimensions["A"].width = 14


# ══════════════════════════════════════════════════════════════════
# SHEET 11: Survey Questions Mapping to COs
# ══════════════════════════════════════════════════════════════════

def _write_survey_questions_mapping(wb: Workbook, survey_questions: Optional[list[dict]]):
    ws = wb.create_sheet(title="Survey Questions Mapping to COs")
    survey_questions = survey_questions or []

    headers = ["Question No.", "Survey Questions", "Mapping to COs"]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    row = 2
    for i, q in enumerate(survey_questions, start=1):
        _cell(ws, row, 1, i, font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 2, q.get("text", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)
        _cell(ws, row, 3, q.get("co_map", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        row += 1

    if not survey_questions:
        _cell(ws, row, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)

    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 70
    ws.column_dimensions["C"].width = 18


# ══════════════════════════════════════════════════════════════════
# SHEET 12: Course feedback survey analysis
# ══════════════════════════════════════════════════════════════════
#
# Confirmed formula spec (from the real template, not assumed):
#   attainment threshold = response value >= 3 on a 1-4 Likert scale
#   (1=Do not agree, 2=Partially agree, 3=Agree, 4=Strongly agree)
#   per-question attainment % = COUNTIF(responses,">=3") / COUNTA(responses)
#   per-CO attainment = average of the per-question % for every question
#   mapped to that CO
# ══════════════════════════════════════════════════════════════════

def _write_course_feedback_survey_analysis(
    wb: Workbook,
    question_labels: list[str],
    question_co_map: list[str],
    responses: Optional[list[list[Optional[int]]]],
    co_labels: list[str],
):
    """
    question_labels: ["Q1", "Q2", ...]
    question_co_map: parallel list, e.g. ["CO-1,CO-2,CO-3", "CO-2", ...]
    responses: one row per student, one column per question, values 1-4.
               Pass None or [] for an empty template.
    co_labels: ["CO1", "CO2", "CO3", "CO4"] — used for the summary table.
    """
    ws = wb.create_sheet(title="Course feedback survey analysis")
    responses = responses or []

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=1 + len(question_labels))
    _cell(ws, 1, 1, "Course End Survey Analysis", font=SECTION_FONT, border=None)

    header_row = 3
    _cell(ws, header_row, 1, "Students", font=LABEL_FONT, fill=LABEL_FILL)
    for j, label in enumerate(question_labels):
        _cell(ws, header_row, 2 + j, label, font=LABEL_FONT, fill=LABEL_FILL)

    data_start_row = header_row + 1
    for r_i, row_vals in enumerate(responses):
        r = data_start_row + r_i
        _cell(ws, r, 1, r_i + 1, font=NORMAL_FONT, fill=VALUE_FILL)
        for j, val in enumerate(row_vals):
            _cell(ws, r, 2 + j, val, font=NORMAL_FONT, fill=VALUE_FILL)

    if not responses:
        _cell(ws, data_start_row, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)
        data_last_row = data_start_row
    else:
        data_last_row = data_start_row + len(responses) - 1

    _cell(ws, data_last_row + 1, 2 + len(question_labels), "Rating: 1=Do not agree; 2=Partially Agree; 3=Agree; 4=Strongly Agree",
          font=NORMAL_FONT, border=None, align=Alignment(horizontal="left"))

    # ── Per-question CO mapping / threshold count / total / attainment % ──
    map_row = data_last_row + 3
    count_row = map_row + 1
    total_row = count_row + 1
    attain_row = total_row + 1

    _cell(ws, map_row - 1, 1, "", border=None)
    for j, label in enumerate(question_labels):
        col = 2 + j
        col_letter = get_column_letter(col)
        _cell(ws, map_row, col, question_co_map[j] if j < len(question_co_map) else "", font=NORMAL_FONT, fill=VALUE_FILL)
        if responses:
            rng = f"{col_letter}{data_start_row}:{col_letter}{data_last_row}"
            _cell(ws, count_row, col, f'=COUNTIF({rng},">=3")', font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, total_row, col, f"=COUNTA({rng})", font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, attain_row, col,
                  f'=IFERROR({col_letter}{count_row}/{col_letter}{total_row},0)',
                  font=NORMAL_FONT, fill=VALUE_FILL, number_format="0%")
        else:
            _cell(ws, count_row, col, "", fill=VALUE_FILL)
            _cell(ws, total_row, col, "", fill=VALUE_FILL)
            _cell(ws, attain_row, col, "", fill=VALUE_FILL)

    _cell(ws, count_row, 1, "No. of student responses with values >=3", font=NORMAL_FONT, align=Alignment(horizontal="left", wrap_text=True), border=None)
    _cell(ws, total_row, 1, "No. of student responses", font=NORMAL_FONT, align=Alignment(horizontal="left", wrap_text=True), border=None)
    _cell(ws, attain_row, 1, "CO Attainment", font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)

    # ── CO-level summary table + chart ──
    summary_row = attain_row + 3
    _cell(ws, summary_row, 1, "Course\nOutcomes", font=LABEL_FONT, fill=HEADER_FILL, align=LEFT_WRAP)
    _cell(ws, summary_row, 2, "Attainment", font=LABEL_FONT, fill=HEADER_FILL)

    for i, co in enumerate(co_labels):
        r = summary_row + 1 + i
        _cell(ws, r, 1, co, font=NORMAL_FONT, fill=VALUE_FILL)
        if responses:
            # Average the attainment % of every question whose mapping text contains this CO.
            matching_cols = [
                get_column_letter(2 + j) for j, m in enumerate(question_co_map)
                if co.replace("CO", "CO-") in m or co in m
            ]
            if matching_cols:
                refs = ",".join(f"{c}{attain_row}" for c in matching_cols)
                _cell(ws, r, 2, f"=AVERAGE({refs})", font=NORMAL_FONT, fill=VALUE_FILL, number_format="0%")
            else:
                _cell(ws, r, 2, "", fill=VALUE_FILL)
        else:
            _cell(ws, r, 2, "", fill=VALUE_FILL)

    if responses and co_labels:
        chart = BarChart()
        chart.title = "CO Attainment - Course End Survey"
        chart.y_axis.numFmt = "0%"
        data = Reference(ws, min_col=2, min_row=summary_row, max_row=summary_row + len(co_labels))
        cats = Reference(ws, min_col=1, min_row=summary_row + 1, max_row=summary_row + len(co_labels))
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, f"D{summary_row}")

    ws.column_dimensions["A"].width = 16
    for j in range(len(question_labels)):
        ws.column_dimensions[get_column_letter(2 + j)].width = 8


# ══════════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════════

# Unused until T4.4 (NBA template compliance)
def generate_nba_workbook(
    cp_parsed: Optional[dict] = None,
    class_test_1: Optional[dict] = None,
    class_test_2: Optional[dict] = None,
    lab_evaluation: Optional[dict] = None,
    assignments: Optional[dict] = None,
    mini_project: Optional[dict] = None,
    class_participation: Optional[dict] = None,
    co_attainment_roster: Optional[list[dict]] = None,
    co_attainment_groups: Optional[list[dict]] = None,
    survey_questions: Optional[list[dict]] = None,
    course_feedback: Optional[dict] = None,
) -> bytes:
    """
    Builds the full 12-sheet NBA workbook.

    Every `*_data` parameter for an assessment sheet is a dict with keys
    matching `_write_assessment_details_grades`'s (co_labels, topics,
    grade_columns, students) or None for an empty template — see that
    function's docstring and NBA_WORKBOOK_SCOPE_ADDENDUM.md §1 for which
    sheets currently have a real pipeline behind them.

    `course_feedback` dict keys: question_labels, question_co_map,
    responses, co_labels — see `_write_course_feedback_survey_analysis`.
    """
    wb = Workbook()

    _write_course_details(wb, cp_parsed or {})
    _write_mapping_sheet(wb, cp_parsed or {})
    _write_assessment_tools_list(wb, cp_parsed or {})

    def _details_sheet(sheet_title, assessment_name, data, id_label="SAP ID"):
        data = data or {}
        _write_assessment_details_grades(
            wb, sheet_title, assessment_name,
            co_labels=data.get("co_labels", []),
            topics=data.get("topics"),
            grade_columns=data.get("grade_columns"),
            students=data.get("students"),
            id_column_label=id_label,
        )

    _details_sheet("Class Test-1(Details & Grades)", "Class Test-1", class_test_1)
    _details_sheet("Class Test-2(Details & Grades)", "Class Test-2", class_test_2)
    _details_sheet("Lab Evaluation(Details&Grades)", "Lab Experiments", lab_evaluation)
    _details_sheet("Assignments (Details & Grades)", "Assignments", assignments)
    _details_sheet("Mini Project (Details & Grades)", "Mini Project", mini_project)
    _details_sheet("Class Participation", "Class Participation", class_participation, id_label="RollNo")

    _write_co_attainment_analysis(wb, co_attainment_roster or [], co_attainment_groups or [])
    _write_survey_questions_mapping(wb, survey_questions)

    course_feedback = course_feedback or {}
    _write_course_feedback_survey_analysis(
        wb,
        question_labels=course_feedback.get("question_labels", [f"Q{i}" for i in range(1, 7)]),
        question_co_map=course_feedback.get("question_co_map", []),
        responses=course_feedback.get("responses"),
        co_labels=course_feedback.get("co_labels", []),
    )

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ══════════════════════════════════════════════════════════════════
# ATTAINMENT SUMMARY SHEETS (CO Attainment / Question Attainment)
# ══════════════════════════════════════════════════════════════════

def _write_co_attainment_summary(wb: Workbook, co_attainment: list[dict]):
    ws = wb.create_sheet(title="CO Attainment")

    headers = ["Course Outcome", "Attainment %"]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    for i, co in enumerate(co_attainment, start=1):
        row = i + 1
        _cell(ws, row, 1, co.get("co", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        _cell(ws, row, 2, co.get("attainment_pct", 0), font=NORMAL_FONT, fill=VALUE_FILL)

    if not co_attainment:
        _cell(ws, 2, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)
    else:
        chart = BarChart()
        chart.title = "CO Attainment"
        chart.y_axis.title = "Attainment %"
        data = Reference(ws, min_col=2, min_row=1, max_row=1 + len(co_attainment))
        cats = Reference(ws, min_col=1, min_row=2, max_row=1 + len(co_attainment))
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, "D2")

    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 16


def _write_question_attainment_detail(wb: Workbook, question_attainment: list[dict]):
    ws = wb.create_sheet(title="Question Attainment")

    headers = [
        "Question No.", "CO(s)", "Max Marks", "Threshold Marks",
        "Students Above Threshold", "Total Students", "Attainment %",
    ]
    for col_idx, h in enumerate(headers, 1):
        _cell(ws, 1, col_idx, h, font=LABEL_FONT, fill=LABEL_FILL)

    # Consolidated per question: if multiple records exist for the same question
    # (e.g. mapped to multiple COs), merge them so each question appears only once (B-14).
    consolidated: list[dict] = []
    seen_q: dict[str, dict] = {}
    for q in (question_attainment or []):
        q_no = str(q.get("question_no", ""))
        co_list = q.get("co_ids", [])
        if isinstance(co_list, str):
            co_list = [c.strip() for c in co_list.split(",") if c.strip()]
        elif not isinstance(co_list, list):
            co_list = [str(co_list)]

        if q_no in seen_q:
            entry = seen_q[q_no]
            for c in co_list:
                if c not in entry["co_ids"]:
                    entry["co_ids"].append(c)
        else:
            entry = {
                "question_no": q_no,
                "co_ids": list(co_list),
                "max_marks": q.get("max_marks", ""),
                "threshold_marks": q.get("threshold_marks", ""),
                "students_above_threshold": q.get("students_above_threshold", ""),
                "total_students": q.get("total_students", ""),
                "attainment_pct": q.get("attainment_pct", ""),
            }
            seen_q[q_no] = entry
            consolidated.append(entry)

    for i, q in enumerate(consolidated, start=1):
        row = i + 1
        _cell(ws, row, 1, q.get("question_no", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        _cell(ws, row, 2, ", ".join(q.get("co_ids", [])), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 3, q.get("max_marks", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 4, q.get("threshold_marks", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 5, q.get("students_above_threshold", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 6, q.get("total_students", ""), font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, row, 7, q.get("attainment_pct", ""), font=NORMAL_FONT, fill=VALUE_FILL)

    if not consolidated:
        _cell(ws, 2, 1, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)

    widths = [14, 20, 12, 14, 20, 14, 14]
    for col_idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = w


def generate_report(
    cp_parsed: Optional[Union[ReportContext, dict]],
    co_attainment: list[dict],
    question_attainment: list[dict],
) -> bytes:
    """
    Builds the report for the active attainment pipeline (run_attainment
    in attainment_service.py): course/CO/PO/mapping data from the CP,
    plus the threshold-based question- and CO-level attainment
    percentages computed from QP + Marks.

    This is deliberately separate from generate_nba_workbook() above.
    That function builds the full 12-sheet NBA accreditation
    data-collection template — per-assessment-type grade sheets (Lab,
    Assignments, Mini Project, Class Participation), a per-student
    roster, and course-feedback survey data. None of that is produced by
    any pipeline in this repo today: the marks extractor
    (modules/marks/marks_extractor.py) only recognizes question-label
    columns and never captures a student ID/name column, so there is no
    student roster anywhere in the system to populate those sheets with.
    Feeding this function's real, computed co_attainment/question_attainment
    into generate_nba_workbook()'s roster/grade-sheet parameters would mean
    inventing student identities that don't exist — so instead this
    function reports the real computed data on its own dedicated sheets.
    """
    wb = Workbook()

    _write_course_details(wb, cp_parsed)
    _write_mapping_sheet(wb, cp_parsed)
    _write_co_attainment_summary(wb, co_attainment or [])
    _write_question_attainment_detail(wb, question_attainment or [])

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
