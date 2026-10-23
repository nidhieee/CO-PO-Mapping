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
from openpyxl.workbook.defined_name import DefinedName

from modules.attainment.engine import ATTAINMENT_THRESHOLD
from services.file_utils import normalize_strength
from services.question_numbers import outcome_sort_key as _outcome_key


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
    # "Sets: A, B (same structure). …" when the paper has sets (M2.5 / M2.5b)
    question_paper_sets: str = ""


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
NO_PSOS_NOTE = "No PSOs in the course policy."

# Every % cell: two decimals shown, full precision kept (NEW-17)
PCT_FORMAT = "0.00"

# The one cell holding the attainment threshold (NEW-16): every threshold
# formula references it, and it is also the workbook name "Threshold"
SETTINGS_SHEET = "Settings"
THRESHOLD_REF = f"{SETTINGS_SHEET}!$B$1"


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
        paper_sets = context.question_paper_sets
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
        paper_sets = context.get("question_paper_sets") or ""
    else:
        program_name = course_name = semester = academic_year = instructor = ""
        theory_hours = lab_hours = tutorial_hours = paper_sets = ""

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
    if paper_sets:
        rows += [(None, None), ("Question paper sets:", paper_sets)]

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
        psos = [{"so_id": p.code, "description": p.description} for p in context.program_specific_outcomes]
        pos = [{"po_id": p.code, "description": p.description} for p in context.program_outcomes]
        cos = [{"co_id": c.code, "description": c.description} for c in context.course_outcomes]
        co_so_mapping = context.co_so_mapping
        co_po_mapping = context.co_po_mapping
    elif isinstance(context, dict):
        sos_raw = context.get("student_outcomes", [])
        sos = [{"so_id": s.get("so_id") or s.get("code") or s.get("id", ""), "description": s.get("description", "")} for s in sos_raw]
        psos = [
            {"so_id": p.get("pso_id") or p.get("po_id") or p.get("code") or p.get("id", ""), "description": p.get("description", "")}
            for p in context.get("program_specific_outcomes", [])
        ]
        pos_raw = context.get("program_outcomes", [])
        pos = [{"po_id": p.get("po_id") or p.get("code") or p.get("id", ""), "description": p.get("description", "")} for p in pos_raw]
        cos_raw = context.get("course_outcomes", [])
        cos = [{"co_id": c.get("co_id") or c.get("code") or c.get("id", ""), "description": c.get("description", "")} for c in cos_raw]
        co_so_mapping = context.get("co_so_mapping", {})
        co_po_mapping = context.get("co_po_mapping", {})
    else:
        sos, psos, pos, cos = [], [], [], []
        co_so_mapping, co_po_mapping = {}, {}

    # By number: CO1 < CO2 < CO10, PO1 < PO2 < PO10 (NEW-17, M2.3b)
    cos = sorted(cos, key=lambda c: _outcome_key(c.get("co_id", "")))
    pos = sorted(pos, key=lambda p: _outcome_key(p.get("po_id", "")))
    psos = sorted(psos, key=lambda p: _outcome_key(p.get("so_id", "")))
    # The template's top block holds the SOs. AttainX has none, so the block
    # shows the PSOs (not repeated in the PO grid); with no PSOs it is left out
    # and one line says so (NEW-17).
    if sos:
        block, block_title, block_map_title = sos, "Student Outcomes:", "Mapping of SOs"
    else:
        block, block_title, block_map_title = psos, "Program Specific Outcomes:", "Mapping of PSOs"
    block_mapping: dict = {}
    for source in (co_po_mapping, co_so_mapping):
        if isinstance(source, dict):
            for co_id, row_map in source.items():
                if isinstance(row_map, dict):
                    block_mapping.setdefault(co_id, {}).update(row_map)

    so_ids = [so.get("so_id", "") for so in block]
    co_ids = [co.get("co_id", "") for co in cos]
    map_col_start = 4  # column D
    if not block:
        _cell(ws, 1, 1, NO_PSOS_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)
        so_last_row = 1
    else:
        # ── Section A: Student Outcomes / PSOs list (top-left) ──
        _cell(ws, 1, 1, block_title, font=SECTION_FONT, align=Alignment(horizontal="left"), border=None)
        for i, so in enumerate(block, start=2):
            _cell(ws, i, 1, so.get("so_id", ""), font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
            _cell(ws, i, 2, so.get("description", ""), font=NORMAL_FONT, fill=VALUE_FILL, align=LEFT_WRAP)

        # ── Section B: Mapping of SOs / PSOs (top-right) ──
        _cell(ws, 2, map_col_start, block_map_title, font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
        for j, so_id in enumerate(so_ids):
            _cell(ws, 2, map_col_start + 1 + j, so_id, font=HEADER_FONT, fill=HEADER_FILL)
        for i, co_id in enumerate(co_ids, start=3):
            _cell(ws, i, map_col_start, co_id, font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
            row_map = block_mapping.get(co_id, {})
            for j, so_id in enumerate(so_ids):
                val = row_map.get(so_id, "")
                c = _cell(ws, i, map_col_start + 1 + j, _strength_letter(val), font=NORMAL_FONT, fill=VALUE_FILL)
                f = _strength_fill(val)
                if f:
                    c.fill = f
        so_last_row = max(1 + len(block), 2 + len(co_ids))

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
    _cell(ws, map2_header_row, map_col_start, "Mapping of COs to\nPOs", font=LABEL_FONT, fill=LABEL_FILL, align=LEFT_WRAP)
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
# ATTAINMENT TABLES (DLD layout, M2.3b)
# ══════════════════════════════════════════════════════════════════
#
# Both reports show an assessment's attainment the way the department's DLD
# template lays it out (docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx
# — styling and label wording only; its formulas are NOT copied: they hold
# constant cut-offs and hard-coded divisors). The numbers follow the engine
# (modules/attainment/engine.py):
#
#   question block — row labels in column B, one column per leaf question
#   (question-number order, NEW-19) from column C:
#     Question No. | COs | Students passing the Question =COUNTIF(marks, ">="&ROUND(max x threshold, 10))
#     | Students attempting the Question =SUM(the 'Attempted <Qn>' helper column of its top-level question)
#     | % Attainment =IF(attempting=0, "", passing/attempting*100)
#   helper columns (M2.3c, the engine's attempt rule) on the hidden sheet
#   'Workings' (M2.4), one row per student aligned with the marks rows:
#     'Absent' =IF(AND(COUNTIF(row's leaf cells,"AB")>0,COUNT(them)=0),1,0); per top-level
#     question 'Attempted <Qn>' =IF(Absent=1,0,IF(COUNT(its leaf cells)>0,1,
#     IF(<compulsory>=1,1,0))), <compulsory> a 1/0 cell under the header.
#     A blank inside an attempted question counts as 0, which never passes.
#   CO summary — the assessment's name in capitals, then 'COs' with one
#   column per CO the assessment tests, and 'Average % Attainment': the simple
#   average of the % of that CO's questions that have one (a two-CO question
#   counts for both). COs it does not test are not shown.
#
# The threshold is the one cell Settings!B1 (named "Threshold").

MARKS_SHEET = "Marks"
QMAP_SHEET = "QMap"
ATTAINMENT_SHEET = "Attainment"
MARKS_MAX_ROW = 2
MARKS_CO_ROW = 3
MARKS_FIRST_STUDENT_ROW = 4
MARKS_FIRST_QUESTION_COL = 4  # D: after SAP ID, Roll no, Name

# The DLD template's look: light-yellow header fill, thin borders, bold
# Times New Roman row labels (wrapped), Cambria for the CO summary
TABLE_HEADER_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
ROW_LABEL_FONT = Font(name="Times New Roman", bold=True, size=12)
TABLE_FONT = Font(name="Times New Roman", size=12)
TABLE_HEADER_FONT = Font(name="Times New Roman", bold=True, size=12)
SUMMARY_TITLE_FONT = Font(name="Cambria", bold=True, size=12)
SUMMARY_FONT = Font(name="Cambria", size=12)
SUMMARY_LABEL_FONT = Font(name="Cambria", size=10)
ROW_LABEL_ALIGN = Alignment(horizontal="left", vertical="center", wrap_text=True)
WRAP_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)

QUESTION_BLOCK_LABELS = (
    "Question No.", "COs", "Students passing the Question", "Students attempting the Question", "% Attainment",
)


def write_attainment_blocks(
    ws,
    *,
    top_row: int,
    title: str,
    questions: list[dict],
    co_codes: list[str],
    marks_ranges: Optional[list[str]] = None,
    max_refs: Optional[list[str]] = None,
    co_formula=None,
    values: Optional[dict] = None,
    attempt_ranges: Optional[list[str]] = None,
) -> dict:
    """Writes the question block from `top_row` and the CO summary under it.

    questions: [{"label", "co_codes"}] in paper order; co_codes: the COs the
    assessment tests, in order. With `marks_ranges` / `max_refs` (one per
    question: the marks column and its max-marks cell, absolute references)
    every count and % is a formula; `co_formula(co, pct_cells, pct_range)`
    gives a CO's average formula (default: IFERROR(AVERAGE(its questions'
    % cells), "")); `attempt_ranges` (one per question: its top-level
    question's 'Attempted' helper column) makes attempting their SUM (else
    COUNT of the marks). Without them, `values` = {"questions": [(passing,
    attempting, pct)], "cos": {co: pct}} is written as is (the legacy pipeline).

    Returns {"pct_row", "pct_cells", "co_cells": {co: "D9"}, "next_row"}."""
    first_col = 3  # C
    labels_row = top_row
    rows = {label: top_row + i for i, label in enumerate(QUESTION_BLOCK_LABELS)}
    for label, row in rows.items():
        _cell(ws, row, 2, label, font=ROW_LABEL_FONT, align=ROW_LABEL_ALIGN,
              fill=TABLE_HEADER_FILL if label == "Question No." else None)

    pct_cells: list[str] = []
    for j, q in enumerate(questions):
        col = first_col + j
        letter = get_column_letter(col)
        pct_cells.append(f"{letter}{rows['% Attainment']}")
        _cell(ws, labels_row, col, q.get("label", ""), font=TABLE_HEADER_FONT, fill=TABLE_HEADER_FILL, align=WRAP_CENTER)
        _cell(ws, rows["COs"], col, ", ".join(q.get("co_codes") or []), font=TABLE_FONT, align=WRAP_CENTER)
        passing_row, attempting_row, pct_row = rows["Students passing the Question"], rows["Students attempting the Question"], rows["% Attainment"]
        if marks_ranges is not None:
            # ROUND: 0.4 x 1.5 is 0.6000000000000001 in floating point; the engine compares exactly
            passing = f'=COUNTIF({marks_ranges[j]},">="&ROUND({max_refs[j]}*{THRESHOLD_REF},10))'
            attempting = f"=SUM({attempt_ranges[j]})" if attempt_ranges else f"=COUNT({marks_ranges[j]})"
            pct = f'=IF({letter}{attempting_row}=0,"",{letter}{passing_row}/{letter}{attempting_row}*100)'
        else:
            passing, attempting, pct = values["questions"][j]
        _cell(ws, passing_row, col, passing, font=TABLE_FONT)
        _cell(ws, attempting_row, col, attempting, font=TABLE_FONT)
        _cell(ws, pct_row, col, pct, font=TABLE_FONT, number_format=PCT_FORMAT)
        ws.column_dimensions[letter].width = max(10, len(str(q.get("label", ""))) + 3)
    ws.column_dimensions["B"].width = max(ws.column_dimensions["B"].width or 0, 22)

    pct_range = (
        f"${get_column_letter(first_col)}${rows['% Attainment']}:"
        f"${get_column_letter(first_col + max(len(questions), 1) - 1)}${rows['% Attainment']}"
    )

    # CO summary: title (assessment name in capitals), 'COs', 'Average % Attainment'
    title_row = rows["% Attainment"] + 2
    header_row, average_row = title_row + 1, title_row + 2
    n_cos = max(len(co_codes), 1)
    if n_cos > 1:
        ws.merge_cells(start_row=title_row, start_column=3, end_row=title_row, end_column=3 + n_cos)
    _cell(ws, title_row, 3, (title or "").upper(), font=SUMMARY_TITLE_FONT, fill=TABLE_HEADER_FILL)
    _cell(ws, header_row, 3, "COs", font=SUMMARY_FONT)
    _cell(ws, average_row, 3, "Average % Attainment", font=SUMMARY_LABEL_FONT, align=WRAP_CENTER)
    co_cells: dict[str, str] = {}
    for k, co in enumerate(co_codes):
        col = 4 + k
        _cell(ws, header_row, col, co, font=SUMMARY_FONT)
        mine = [cell for cell, q in zip(pct_cells, questions) if co in (q.get("co_codes") or [])]
        if marks_ranges is not None:
            formula = co_formula(co, mine, pct_range) if co_formula else f'=IFERROR(AVERAGE({",".join(mine)}),"")'
        else:
            formula = values["cos"].get(co, "")
        _cell(ws, average_row, col, formula, font=SUMMARY_FONT, number_format=PCT_FORMAT)
        co_cells[co] = f"{get_column_letter(col)}{average_row}"
    ws.row_dimensions[average_row].height = 30
    return {
        "pct_row": rows["% Attainment"], "pct_cells": pct_cells, "co_cells": co_cells,
        "average_row": average_row, "next_row": average_row + 1,
    }


def attempt_units(questions: list[dict]) -> list[tuple[str, bool, list[int]]]:
    """The top-level questions of `questions` in order: (label, compulsory,
    indexes of its leaves). A question without "unit" is its own."""
    units: dict[str, tuple[str, bool, list[int]]] = {}
    for j, q in enumerate(questions):
        unit = str(q.get("unit") or q.get("label") or f"#{j}")
        if unit not in units:
            units[unit] = (unit, bool(q.get("compulsory", True)), [])
        units[unit][2].append(j)
    return list(units.values())


WORKINGS_SHEET = "Workings"


def workings_sheet(wb: Workbook):
    """The hidden sheet with the attempt rule's helper columns (M2.4, DEC-109):
    hidden, not veryHidden, so anyone checking a number can unhide it."""
    ws = wb.create_sheet(title=WORKINGS_SHEET)
    ws.sheet_state = "hidden"
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 10
    return ws


def write_attempt_block(
    ws, *, questions: list[dict], marks_sheet: str, mark_cols: list[int], sap_col: int,
    first_mark_row: int, student_count: int, header_row: int, flag_row: int, first_row: int,
    title: Optional[str] = None,
) -> list[str]:
    """The attempt rule (M2.3c, engine.attempt_marks) as helper columns on the
    Workings sheet `ws`, one row per student: row `first_row + i` is the
    student on row `first_mark_row + i` of `marks_sheet`. A: the SAP ID (a
    link), B: 'Absent' (1 when the row has AB and no number), then one
    'Attempted <Qn>' column per top-level question, its compulsory flag (1 /
    0, an input) in `flag_row`. `title` (the class workbook's card name) goes
    on the row above the header. Returns, per question, the absolute range of
    its top-level question's Attempted column, sheet included (for SUM)."""
    sheet = quote_sheetname(marks_sheet)
    workings = quote_sheetname(ws.title)
    if title:
        _cell(ws, header_row - 1, 1, title, font=SECTION_FONT, border=None, align=Alignment(horizontal="left"))
    _cell(ws, header_row, 1, "SAP ID", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, header_row, 2, "Absent", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, flag_row, 1, "Compulsory (1/0)", font=LABEL_FONT, fill=LABEL_FILL)
    units = attempt_units(questions)
    last_row = first_row + max(student_count, 1) - 1
    unit_ranges: dict[int, str] = {}
    for k, (label, compulsory, members) in enumerate(units):
        col = 3 + k
        letter = get_column_letter(col)
        _cell(ws, header_row, col, f"Attempted {label}", font=LABEL_FONT, fill=LABEL_FILL, align=WRAP_CENTER)
        _cell(ws, flag_row, col, 1 if compulsory else 0, font=NORMAL_FONT, fill=VALUE_FILL)
        ws.column_dimensions[letter].width = max(ws.column_dimensions[letter].width or 0, len(label) + 11)
        for j in members:
            unit_ranges[j] = f"{workings}!${letter}${first_row}:${letter}${last_row}"
    letters = [get_column_letter(c) for c in mark_cols]
    if not letters:
        return []
    for i in range(student_count):
        r, mr = first_row + i, first_mark_row + i
        marks = f"{sheet}!{letters[0]}{mr}:{letters[-1]}{mr}"
        _cell(ws, r, 1, f"={sheet}!{get_column_letter(sap_col)}{mr}", font=NORMAL_FONT)
        _cell(ws, r, 2, f'=IF(AND(COUNTIF({marks},"AB")>0,COUNT({marks})=0),1,0)', font=NORMAL_FONT)
        for k, (_, _, members) in enumerate(units):
            col = 3 + k
            cells = ",".join(f"{sheet}!{letters[j]}{mr}" for j in members)
            flag = f"{get_column_letter(col)}${flag_row}"
            _cell(ws, r, col, f"=IF($B{r}=1,0,IF(COUNT({cells})>0,1,IF({flag}=1,1,0)))", font=NORMAL_FONT)
    return [unit_ranges[j] for j in range(len(questions))]


def set_co_rows(questions: list[dict], sets: list[str], set_tags: dict) -> list[tuple[int, str]]:
    """(question index, CO) pairs some set tags, in question then CO order."""
    rows = []
    for j in range(len(questions)):
        codes = sorted({c for label in sets for c in (set_tags.get(label) or [[]] * len(questions))[j]},
                       key=_outcome_key)
        rows.extend((j, code) for code in codes)
    return rows


def write_set_co_table(
    ws, *, top_row: int, left_col: int, questions: list[dict], sets: list[str], set_tags: dict,
    tag_cell, set_range: str, marks_ranges: list[str], max_refs: list[str], attempt_ranges: list[str],
) -> dict:
    """Several sets (M2.5b, DEC-112): one row per (question, CO) some set
    tags, over the students whose OWN set tags it. With the set column
    `set_range` (Marks / Details) and each set's tag cell (1 / 0, an input):

      Students passing    = Σ over sets L: tag(L, CO, q) × COUNTIFS(set = L, mark >= threshold)
      Students attempting = Σ over sets L: tag(L, CO, q) × SUMIFS(Attempted <its question>, set = L)
      % Attainment        = IF(attempting = 0, "", passing / attempting × 100)

    `tag_cell(label, co, j)` -> the absolute reference of that tag. Returns
    {co: [absolute % cells]} for the CO summary's averages."""
    sheet = quote_sheetname(ws.title)
    _cell(ws, top_row, left_col, "Per set: each student with their own set's COs", font=SECTION_FONT, border=None,
          align=Alignment(horizontal="left"))
    header = top_row + 1
    for k, text in enumerate(("Question", "CO", "Students passing", "Students attempting", "% Attainment")):
        _cell(ws, header, left_col + k, text, font=LABEL_FONT, fill=LABEL_FILL, align=WRAP_CENTER)
    out: dict = {}
    for i, (j, co) in enumerate(set_co_rows(questions, sets, set_tags)):
        r = header + 1 + i
        letter = lambda k: get_column_letter(left_col + k)  # noqa: E731
        threshold = f'">="&ROUND({max_refs[j]}*{THRESHOLD_REF},10)'
        passing = "+".join(
            f'{tag_cell(label, co, j)}*COUNTIFS({set_range},"{label}",{marks_ranges[j]},{threshold})' for label in sets
        )
        attempting = "+".join(
            f'{tag_cell(label, co, j)}*SUMIFS({attempt_ranges[j]},{set_range},"{label}")' for label in sets
        )
        _cell(ws, r, left_col, questions[j].get("label", ""), font=NORMAL_FONT)
        _cell(ws, r, left_col + 1, co, font=NORMAL_FONT)
        _cell(ws, r, left_col + 2, f"={passing}", font=NORMAL_FONT)
        _cell(ws, r, left_col + 3, f"={attempting}", font=NORMAL_FONT)
        _cell(ws, r, left_col + 4, f'=IF({letter(3)}{r}=0,"",{letter(2)}{r}/{letter(3)}{r}*100)', font=NORMAL_FONT,
              number_format=PCT_FORMAT)
        out.setdefault(co, []).append(f"{sheet}!${letter(4)}${r}")
    for k in range(5):
        width = ws.column_dimensions[get_column_letter(left_col + k)].width or 0
        ws.column_dimensions[get_column_letter(left_col + k)].width = max(width, 12)
    return out


def write_set_tag_grid(ws, *, top_row: int, left_col: int, questions: list[dict], sets: list[str], set_tags: dict,
                       co_codes: list[str]):
    """Each set's CO tags, 1 / 0 (inputs): one row per (set, CO), the
    questions across. Returns tag_cell(label, co, j) -> absolute reference."""
    sheet = quote_sheetname(ws.title)
    _cell(ws, top_row, left_col, "Set", font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, top_row, left_col + 1, "CO \\ Question", font=LABEL_FONT, fill=LABEL_FILL)
    for j, q in enumerate(questions):
        _cell(ws, top_row, left_col + 2 + j, q.get("label", ""), font=LABEL_FONT, fill=LABEL_FILL)
    where: dict = {}
    r = top_row
    for label in sets:
        tags = set_tags.get(label) or [[] for _ in questions]
        for co in co_codes:
            r += 1
            _cell(ws, r, left_col, label, font=NORMAL_FONT, fill=VALUE_FILL)
            _cell(ws, r, left_col + 1, co, font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
            for j in range(len(questions)):
                _cell(ws, r, left_col + 2 + j, 1 if co in (tags[j] if j < len(tags) else []) else 0,
                      font=NORMAL_FONT, fill=VALUE_FILL)
                where[(label, co, j)] = f"{sheet}!${get_column_letter(left_col + 2 + j)}${r}"
    return lambda label, co, j: where[(label, co, j)]


def _write_settings_sheet(wb: Workbook, threshold) -> None:
    ws = wb.create_sheet(title=SETTINGS_SHEET)
    _cell(ws, 1, 1, "Attainment threshold (share of the max marks)", font=LABEL_FONT, fill=LABEL_FILL,
          align=Alignment(horizontal="left"))
    _cell(ws, 1, 2, float(threshold), font=NORMAL_FONT, fill=VALUE_FILL, number_format="0%")
    _cell(ws, 2, 1, "A student attains a question with marks >= threshold x max marks.", font=NORMAL_FONT,
          align=Alignment(horizontal="left"), border=None)
    ws.column_dimensions["A"].width = 46
    ws.column_dimensions["B"].width = 12
    wb.defined_names["Threshold"] = DefinedName("Threshold", attr_text=THRESHOLD_REF)


MARKS_SET_COL = 4  # D, when the paper has several sets (M2.5b)


def marks_first_col(has_sets: bool) -> int:
    """The Marks sheet's first question column: D, or E after the Set column."""
    return MARKS_FIRST_QUESTION_COL + (1 if has_sets else 0)


def _write_marks_sheet(wb: Workbook, questions: list[dict], students: list[dict], has_sets: bool = False) -> None:
    """SAP ID, Roll no, Name, [Set] and the question columns only: the attempt
    rule's helper columns are on the hidden Workings sheet (M2.4)."""
    ws = wb.create_sheet(title=MARKS_SHEET)
    first = marks_first_col(has_sets)
    for col, header in enumerate(("SAP ID", "Roll no", "Name", *(("Set",) if has_sets else ())), start=1):
        _cell(ws, 1, col, header, font=LABEL_FONT, fill=LABEL_FILL)
    _cell(ws, MARKS_MAX_ROW, 3, "Max marks", font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
    _cell(ws, MARKS_CO_ROW, 3, "CO", font=LABEL_FONT, fill=LABEL_FILL, align=Alignment(horizontal="left"))
    for j, q in enumerate(questions):
        col = first + j
        _cell(ws, 1, col, q.get("label", ""), font=LABEL_FONT, fill=LABEL_FILL)
        _cell(ws, MARKS_MAX_ROW, col, float(q.get("max_marks") or 0), font=NORMAL_FONT, fill=LABEL_FILL)
        _cell(ws, MARKS_CO_ROW, col, ", ".join(q.get("co_codes") or []), font=NORMAL_FONT, fill=LABEL_FILL)
        ws.column_dimensions[get_column_letter(col)].width = max(9, len(str(q.get("label", ""))) + 3)

    for i, student in enumerate(students):
        r = MARKS_FIRST_STUDENT_ROW + i
        _cell(ws, r, 1, student.get("sap_id") or "", font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, r, 2, student.get("roll_no") or "", font=NORMAL_FONT, fill=VALUE_FILL)
        _cell(ws, r, 3, student.get("name") or "", font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        if has_sets:
            _cell(ws, r, MARKS_SET_COL, student.get("set_label") or "", font=NORMAL_FONT, fill=VALUE_FILL)
        for j, value in enumerate(student.get("marks") or []):
            # A number, "AB" or blank, exactly as stored
            cell_value = float(value) if isinstance(value, (int, float, Decimal)) else (value or None)
            _cell(ws, r, first + j, cell_value, font=NORMAL_FONT, fill=VALUE_FILL)

    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 9
    ws.column_dimensions["C"].width = 28
    ws.freeze_panes = ws.cell(MARKS_FIRST_STUDENT_ROW, first)


def _write_qmap_sheet(wb: Workbook, questions: list[dict], co_codes: list[str]) -> None:
    """CO x question, 1 / 0: one row per CO, the questions across in the same
    order as the Attainment sheet's columns, so a CO's average is one
    SUMPRODUCT over its row."""
    ws = wb.create_sheet(title=QMAP_SHEET)
    _cell(ws, 1, 1, "CO \\ Question", font=LABEL_FONT, fill=LABEL_FILL)
    for j, q in enumerate(questions):
        _cell(ws, 1, 2 + j, q.get("label", ""), font=LABEL_FONT, fill=LABEL_FILL)
    for k, co in enumerate(co_codes):
        r = 2 + k
        _cell(ws, r, 1, co, font=NORMAL_FONT, fill=VALUE_FILL, align=Alignment(horizontal="left"))
        for j, q in enumerate(questions):
            _cell(ws, r, 2 + j, 1 if co in (q.get("co_codes") or []) else 0, font=NORMAL_FONT, fill=VALUE_FILL)
    ws.column_dimensions["A"].width = 16


def _co_chart(ws, header_row: int, average_row: int, n_cos: int, anchor: str) -> None:
    chart = BarChart()
    chart.title = "CO Attainment"
    chart.y_axis.title = "Average % Attainment"
    data = Reference(ws, min_col=4, max_col=3 + n_cos, min_row=average_row, max_row=average_row)
    cats = Reference(ws, min_col=4, max_col=3 + n_cos, min_row=header_row, max_row=header_row)
    chart.add_data(data, from_rows=True, titles_from_data=False)
    chart.set_categories(cats)
    chart.legend = None
    ws.add_chart(chart, anchor)


def _write_attainment_sheet(
    ws, *, title: str, questions: list[dict], co_codes: list[str],
    last_student_row: Optional[int] = None, values: Optional[dict] = None,
    attempt_ranges: Optional[list[str]] = None, first_col: int = MARKS_FIRST_QUESTION_COL,
    co_cells: Optional[dict] = None,
) -> None:
    """The question block and the CO summary (DLD layout). With
    `last_student_row` the cells are formulas over the Marks sheet, the CO
    averages SUMPRODUCTs over QMap and attempting the SUM of the Marks
    Workings sheet's Attempted columns; with `values` they are written as is."""
    _cell(ws, 1, 2, "Assessment:", font=ROW_LABEL_FONT, align=ROW_LABEL_ALIGN, border=None)
    _cell(ws, 1, 3, title, font=ROW_LABEL_FONT, align=Alignment(horizontal="left"), border=None)
    if not questions:
        _cell(ws, 3, 2, NO_DATA_NOTE, font=NORMAL_FONT, align=Alignment(horizontal="left"), border=None)
        return

    kwargs: dict = {}
    if last_student_row is not None:
        letters = [get_column_letter(first_col + j) for j in range(len(questions))]
        kwargs["marks_ranges"] = [
            f"{MARKS_SHEET}!${c}${MARKS_FIRST_STUDENT_ROW}:${c}${last_student_row}" for c in letters
        ]
        kwargs["max_refs"] = [f"{MARKS_SHEET}!${c}${MARKS_MAX_ROW}" for c in letters]
        kwargs["attempt_ranges"] = attempt_ranges
        qmap_last = get_column_letter(1 + len(questions))

        def co_formula(co: str, pct_cells: list[str], pct_range: str) -> str:
            if co_cells is not None:
                # Several sets (M2.5b): the average of the CO's per-set rows on Workings
                return f'=IFERROR(AVERAGE({",".join(co_cells.get(co) or [])}),"")'
            row = 2 + co_codes.index(co)
            if len(questions) == 1:
                # One question (a marks-only card): its % when QMap ticks the CO. Same
                # value as the SUMPRODUCT form, which pycel cannot evaluate over
                # one-cell ranges (M2.6, found by scripts/verify_attainment.py)
                pct = pct_range.split(":")[0]
                return f'=IF(AND({QMAP_SHEET}!$B${row}=1,ISNUMBER({pct})),{pct},"")'
            qmap = f"{QMAP_SHEET}!$B${row}:${qmap_last}${row}"
            return f'=IFERROR(SUMPRODUCT({qmap},{pct_range})/SUMPRODUCT({qmap},--ISNUMBER({pct_range})),"")'

        kwargs["co_formula"] = co_formula
    else:
        kwargs["values"] = values

    block = write_attainment_blocks(ws, top_row=3, title=title, questions=questions, co_codes=co_codes, **kwargs)
    if co_codes:
        _co_chart(ws, block["average_row"] - 1, block["average_row"], len(co_codes), f"B{block['next_row'] + 1}")
    ws.freeze_panes = ws.cell(4, 3)


def _legacy_attainment_values(co_attainment: list[dict], question_attainment: list[dict]) -> tuple[list, list, dict]:
    """The legacy pipeline's computed values in the Attainment layout: one
    column per question (several CO rows of a question merged, B-14)."""
    questions: list[dict] = []
    seen: dict[str, dict] = {}
    for q in question_attainment or []:
        q_no = str(q.get("question_no", ""))
        co_list = q.get("co_ids", [])
        if isinstance(co_list, str):
            co_list = [c.strip() for c in co_list.split(",") if c.strip()]
        elif not isinstance(co_list, list):
            co_list = [str(co_list)]
        if q_no in seen:
            seen[q_no]["co_codes"] += [c for c in co_list if c not in seen[q_no]["co_codes"]]
            continue
        seen[q_no] = {
            "label": q_no, "co_codes": list(co_list),
            "row": (q.get("students_above_threshold", ""), q.get("total_students", ""), q.get("attainment_pct", "")),
        }
        questions.append(seen[q_no])
    cos = {str(c.get("co", "")): c.get("attainment_pct", "") for c in co_attainment or []}
    co_codes = sorted(cos, key=_outcome_key)
    return questions, co_codes, {"questions": [q["row"] for q in questions], "cos": cos}


def generate_report(
    cp_parsed: Optional[Union[ReportContext, dict]],
    co_attainment: list[dict],
    question_attainment: list[dict],
    marks: Optional[dict] = None,
    threshold=ATTAINMENT_THRESHOLD,
) -> bytes:
    """
    Builds the per-assessment attainment report: Course Details, Mapping
    (POs+SOs), Attainment (the DLD question block and CO summary), and with
    the marks also Marks, QMap, Settings and the hidden Workings sheet (the
    attempt rule's helper columns, M2.4).

    `marks` (the API's per-assessment report, NEW-16, M2.3b):
        {"assessment_name": str,
         "questions": [{"label", "max_marks", "co_codes": [...],     # leaf questions, number order
                        "unit": "Q4", "compulsory": bool}],             # its top-level question
         "students": [{"sap_id", "roll_no", "name", "marks": [number | "AB" | None per question]}],
         "co_codes": [...]}                                         # the COs it tests, in order
    With it every count and % on Attainment is a live formula over Marks,
    QMap and the Settings threshold. Without it (the legacy pipeline, which
    has no student roster) Attainment holds `question_attainment` /
    `co_attainment` as values.

    This is deliberately separate from generate_nba_workbook() above, the
    full 12-sheet NBA template whose per-type grade sheets and survey data
    no pipeline produces.
    """
    wb = Workbook()

    _write_course_details(wb, cp_parsed)
    _write_mapping_sheet(wb, cp_parsed)
    if marks is not None:
        questions = list(marks.get("questions") or [])
        co_codes = list(marks.get("co_codes") or [])
        students = list(marks.get("students") or [])
        sets = list(marks.get("sets") or [])
        has_sets = len(sets) > 1
        first = marks_first_col(has_sets)
        last_student_row = MARKS_FIRST_STUDENT_ROW + max(len(students), 1) - 1
        attainment = wb.create_sheet(title=ATTAINMENT_SHEET)
        _write_marks_sheet(wb, questions, students, has_sets)
        tag_cell = None
        if has_sets:
            # One block per set: (set, CO) rows of 1 / 0 (M2.5b)
            qmap = wb.create_sheet(title=QMAP_SHEET)
            tag_cell = write_set_tag_grid(qmap, top_row=1, left_col=1, questions=questions, sets=sets,
                                          set_tags=marks.get("set_tags") or {}, co_codes=co_codes)
            qmap.column_dimensions["B"].width = 16
        else:
            _write_qmap_sheet(wb, questions, co_codes)
        _write_settings_sheet(wb, threshold)
        # The attempt rule on the hidden Workings sheet, rows aligned with Marks (M2.4)
        workings = workings_sheet(wb)
        mark_cols = [first + j for j in range(len(questions))]
        attempt_ranges = write_attempt_block(
            workings, questions=questions, marks_sheet=MARKS_SHEET,
            mark_cols=mark_cols, sap_col=1,
            first_mark_row=MARKS_FIRST_STUDENT_ROW, student_count=len(students),
            header_row=1, flag_row=MARKS_MAX_ROW, first_row=MARKS_FIRST_STUDENT_ROW,
        )
        co_cells = None
        if has_sets:
            letters = [get_column_letter(c) for c in mark_cols]
            set_letter = get_column_letter(MARKS_SET_COL)
            co_cells = write_set_co_table(
                workings, top_row=1, left_col=3 + len(attempt_units(questions)) + 1, questions=questions, sets=sets,
                set_tags=marks.get("set_tags") or {}, tag_cell=tag_cell,
                set_range=f"{MARKS_SHEET}!${set_letter}${MARKS_FIRST_STUDENT_ROW}:${set_letter}${last_student_row}",
                marks_ranges=[f"{MARKS_SHEET}!${c}${MARKS_FIRST_STUDENT_ROW}:${c}${last_student_row}" for c in letters],
                max_refs=[f"{MARKS_SHEET}!${c}${MARKS_MAX_ROW}" for c in letters],
                attempt_ranges=attempt_ranges,
            )
        _write_attainment_sheet(
            attainment, title=marks.get("assessment_name") or "Assessment", questions=questions,
            co_codes=co_codes, last_student_row=last_student_row, attempt_ranges=attempt_ranges,
            first_col=first, co_cells=co_cells,
        )
    else:
        questions, co_codes, values = _legacy_attainment_values(co_attainment, question_attainment)
        _write_attainment_sheet(
            wb.create_sheet(title=ATTAINMENT_SHEET), title="Assessment", questions=questions, co_codes=co_codes,
            values=values,
        )

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
