"""The AttainX marks template (T3.2): build it, read it back, sign it.

Pure openpyxl, no database: services/marks_template_service.py decides
what goes in (the assessment, its scorable questions, groups) and what a
filled-in template means for the database.

Sheet "Marks" (protected; only the student cells are editable):

    row 1-4   header block: Exam, Course, Class, Total marks
    row 5     optional questions ("Q2–Q4: any 2"), when the paper has any
    row 6     how to fill it in (blank / 0 / AB; not checked on upload)
    row 7     SAP ID | Roll no | Name | [Set] | one column per scorable question | Final
              (Set: only when the paper has several sets, M2.5b — a dropdown of
              the labels; each student is scored with their own set's COs)
    row 8     Max marks
    row 9     CO
    row 10+   200 blank student rows (Final is a formula)

Sheet "_meta" (veryHidden): template kind and version, assessment id,
question ids in column order, the time the question paper (marks-only:
the course policy) was verified, the set labels when there are several
("A,B"; signed only when present, so a one-set template signs as before),
and an HMAC-SHA256 signature over them.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO
from typing import Optional

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

TEMPLATE_KIND = "attainx-marks"
TEMPLATE_VERSION = "1"
MARKS_SHEET = "Marks"
META_SHEET = "_meta"

HEADER_ROW = 7
MAX_ROW = 8
CO_ROW = 9
FIRST_STUDENT_ROW = 10
STUDENT_ROWS = 200
FIRST_QUESTION_COL = 4  # D: after SAP ID, Roll no, Name
FIXED_HEADERS = ("SAP ID", "Roll no", "Name")
SET_HEADER = "Set"
SET_COL = 4  # D, when the paper has several sets
FINAL_HEADER = "Final"

# Row 6 (M2.3c): the attempt rule. Not part of the header check, so a
# template downloaded before it still uploads.
FILL_IN_NOTE = (
    "Blank inside a question the student answered counts as 0. Leave a whole optional question blank "
    "if it was not attempted. AB = absent (whole row). Don't insert, remove or move columns. "
    "Final is worked out for you."
)

# Column ids of a marks-only assessment's one "Marks" column
MARKS_ONLY_COLUMN_ID = "marks"

_META_KEYS = ("template", "version", "assessment_id", "question_ids", "verified_at")

_HEADER_FILL = PatternFill("solid", fgColor="E2E8F0")
_INFO_FILL = PatternFill("solid", fgColor="F1F5F9")
_FINAL_FILL = PatternFill("solid", fgColor="F8FAFC")
_THIN = Side(style="thin", color="CBD5E1")
_BOX = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


@dataclass
class TemplateColumn:
    id: str                 # question UUID as text, or MARKS_ONLY_COLUMN_ID
    label: str              # "Q1(a)(i)" / "Marks"
    max_marks: Decimal
    co: str = ""            # "CO1, CO2"
    note: str = ""          # optional-group note on the header cell


@dataclass
class TemplateGroup:
    label: str                      # "Q2–Q4"
    choose_count: int
    members: list[list[int]]        # per member question, its column indexes


@dataclass
class TemplateSpec:
    assessment_id: str
    exam: str
    course: str
    class_text: str
    total_marks: Decimal
    columns: list[TemplateColumn]
    compulsory: list[int]           # column indexes not in any optional group
    groups: list[TemplateGroup] = field(default_factory=list)
    verified_at: str = ""
    # "Sets: A, B (same structure). Write each student's set …" (M2.5 / M2.5b), added to row 6
    sets_note: str = ""
    # The set labels when there are several (M2.5b): a Set column after Name
    sets: list[str] = field(default_factory=list)

    @property
    def has_sets(self) -> bool:
        return len(self.sets) > 1

    @property
    def first_col(self) -> int:
        """The first question column: D, or E after the Set column."""
        return FIRST_QUESTION_COL + (1 if self.has_sets else 0)

    @property
    def fixed_headers(self) -> tuple:
        return (*FIXED_HEADERS, SET_HEADER) if self.has_sets else FIXED_HEADERS


def sign(key: str, values: dict) -> str:
    message = "\n".join(f"{k}={values.get(k, '')}" for k in _META_KEYS)
    if values.get("sets"):
        # Signed only when present: a one-set template signs exactly as before
        message += f"\nsets={values['sets']}"
    return hmac.new(key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def number_text(value) -> str:
    d = Decimal(str(value))
    return str(int(d)) if d == d.to_integral_value() else format(d.normalize(), "f")


def final_score(values: list[Optional[float]], compulsory: list[int], groups: list[TemplateGroup]) -> float:
    """The app's Final for one student: the compulsory marks plus the best
    `choose_count` members of each optional group (a member's marks are the
    sum of its columns). Blank and AB count as 0. Same rule as the template's
    formula; the file's own Final column is never read."""
    def v(i: int) -> float:
        return values[i] or 0.0
    total = sum(v(i) for i in compulsory)
    for group in groups:
        member_totals = sorted((sum(v(i) for i in cols) for cols in group.members), reverse=True)
        total += sum(member_totals[: group.choose_count])
    return round(total, 4)


def _final_formula(row: int, spec: TemplateSpec) -> str:
    letter = lambda i: f"{get_column_letter(spec.first_col + i)}{row}"  # noqa: E731
    parts = []
    if spec.compulsory:
        parts.append("SUM(" + ",".join(letter(i) for i in spec.compulsory) + ")")
    for group in spec.groups:
        sums = ",".join("SUM(" + ",".join(letter(i) for i in cols) + ")" for cols in group.members)
        index = ",".join(str(n + 1) for n in range(len(group.members)))
        choose = f"CHOOSE({{{index}}},{sums})"
        parts.extend(f"LARGE({choose},{j + 1})" for j in range(min(group.choose_count, len(group.members))))
    first = letter(0)
    last = letter(len(spec.columns) - 1)
    return f'=IF(COUNTA({first}:{last})=0,"",{"+".join(parts) or "0"})'


def build_template(spec: TemplateSpec, key: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = MARKS_SHEET
    n = len(spec.columns)
    first = spec.first_col
    final_col = first + n
    last_row = FIRST_STUDENT_ROW + STUDENT_ROWS - 1

    # Header block (locked)
    block = [("Exam", spec.exam), ("Course", spec.course), ("Class", spec.class_text),
             ("Total marks", float(spec.total_marks))]
    if spec.groups:
        block.append(("Optional questions", "; ".join(f"{g.label}: any {g.choose_count}" for g in spec.groups)))
    for r, (label, value) in enumerate(block, start=1):
        ws.cell(r, 1, label).font = Font(bold=True)
        ws.cell(r, 2, value)
        ws.cell(r, 1).fill = _INFO_FILL
    ws.cell(6, 1, f"{FILL_IN_NOTE} {spec.sets_note}".strip()).font = Font(italic=True, color="475569")

    # Table header, Max marks and CO rows (locked)
    headers = [*spec.fixed_headers, *(c.label for c in spec.columns), FINAL_HEADER]
    for c, text in enumerate(headers, start=1):
        cell = ws.cell(HEADER_ROW, c, text)
        cell.font = Font(bold=True)
        cell.fill = _HEADER_FILL
        cell.border = _BOX
        cell.alignment = Alignment(horizontal="center")
    ws.cell(MAX_ROW, 1, "Max marks").font = Font(bold=True)
    ws.cell(CO_ROW, 1, "CO").font = Font(bold=True)
    for i, column in enumerate(spec.columns):
        col = first + i
        ws.cell(MAX_ROW, col, float(column.max_marks))
        ws.cell(CO_ROW, col, column.co)
        if column.note:
            ws.cell(HEADER_ROW, col).comment = Comment(column.note, "AttainX")
    ws.cell(MAX_ROW, final_col, float(spec.total_marks))
    for r in (MAX_ROW, CO_ROW):
        for c in range(1, final_col + 1):
            ws.cell(r, c).fill = _INFO_FILL
            ws.cell(r, c).border = _BOX
            ws.cell(r, c).alignment = Alignment(horizontal="center") if c >= first else Alignment()

    # Student rows: editable cells, Final formula (locked)
    unlocked = Protection(locked=False)
    for r in range(FIRST_STUDENT_ROW, last_row + 1):
        for c in range(1, final_col):
            cell = ws.cell(r, c)
            cell.protection = unlocked
            cell.border = _BOX
            if c <= 2:
                cell.number_format = "@"
        final = ws.cell(r, final_col, _final_formula(r, spec))
        final.fill = _FINAL_FILL
        final.border = _BOX
        final.font = Font(bold=True)

    # Validation: SAP ID digits only; marks 0..max (decimals) or AB
    sap = DataValidation(
        type="custom",
        formula1=('AND(ISNUMBER(-A{r}),ISERROR(SEARCH(".",A{r})),ISERROR(SEARCH("-",A{r})),'
                  'ISERROR(SEARCH("+",A{r})),ISERROR(SEARCH("e",A{r})),ISERROR(SEARCH(" ",A{r})))').format(r=FIRST_STUDENT_ROW),
        allow_blank=True, showErrorMessage=True,
        errorTitle="SAP ID", error="The SAP ID can only contain digits.",
    )
    sap.add(f"A{FIRST_STUDENT_ROW}:A{last_row}")
    ws.add_data_validation(sap)
    for i, column in enumerate(spec.columns):
        letter = get_column_letter(first + i)
        top = f"{letter}{FIRST_STUDENT_ROW}"
        mx = number_text(column.max_marks)
        dv = DataValidation(
            type="custom",
            formula1=f'OR(AND(ISNUMBER({top}),{top}>=0,{top}<={mx}),UPPER(TRIM({top}))="AB")',
            allow_blank=True, showErrorMessage=True,
            errorTitle=column.label, error=f"Enter a mark from 0 to {mx}, or AB if the student was absent.",
        )
        dv.add(f"{top}:{letter}{last_row}")
        ws.add_data_validation(dv)

    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 30
    for i in range(n):
        ws.column_dimensions[get_column_letter(first + i)].width = max(9, len(spec.columns[i].label) + 3)
    ws.column_dimensions[get_column_letter(final_col)].width = 10
    ws.freeze_panes = ws.cell(FIRST_STUDENT_ROW, first)
    if spec.has_sets:
        # The set each student wrote: a dropdown of the labels (M2.5b)
        ws.column_dimensions[get_column_letter(SET_COL)].width = 7
        choice = DataValidation(
            type="list", formula1='"' + ",".join(spec.sets) + '"', allow_blank=True, showErrorMessage=True,
            errorTitle=SET_HEADER, error=f"Choose the student's set: {', '.join(spec.sets)}.",
        )
        choice.add(f"{get_column_letter(SET_COL)}{FIRST_STUDENT_ROW}:{get_column_letter(SET_COL)}{last_row}")
        ws.add_data_validation(choice)
    ws.protection.sheet = True
    ws.protection.formatColumns = False
    ws.protection.insertColumns = True
    ws.protection.deleteColumns = True

    # Signed metadata (very hidden)
    values = {
        "template": TEMPLATE_KIND,
        "version": TEMPLATE_VERSION,
        "assessment_id": spec.assessment_id,
        "question_ids": ",".join(c.id for c in spec.columns),
        "verified_at": spec.verified_at,
    }
    keys = list(_META_KEYS)
    if spec.has_sets:
        values["sets"] = ",".join(spec.sets)
        keys.append("sets")
    meta = wb.create_sheet(META_SHEET)
    for r, k in enumerate(keys, start=1):
        meta.cell(r, 1, k)
        meta.cell(r, 2, values[k])
    meta.cell(len(keys) + 1, 1, "signature")
    meta.cell(len(keys) + 1, 2, sign(key, values))
    meta.sheet_state = "veryHidden"
    meta.protection.sheet = True

    # Protect workbook structure (no unhide/delete/rename/add sheets, T4.2)
    wb.security.lockStructure = True

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


# ── Reading a filled-in template ────────────────────────────────────────────

class NotATemplate(Exception):
    """No readable AttainX metadata: not our template (or not this format)."""


@dataclass
class TemplateRow:
    row: int
    sap: object
    roll: object
    name: object
    cells: list[object]
    set_label: object = None   # the Set column, when the template has one


@dataclass
class ReadTemplate:
    meta: dict
    signature: str
    header: list[object]     # row 7 as found, A .. Final
    rows: list[TemplateRow]


def read_template(content: bytes) -> ReadTemplate:
    """The raw values of a filled-in template. Raises NotATemplate when the
    workbook has no Marks / _meta sheet or no template marker."""
    try:
        wb = load_workbook(BytesIO(content), data_only=True)
    except Exception as exc:  # corrupt / not a workbook openpyxl understands
        raise NotATemplate() from exc
    if MARKS_SHEET not in wb.sheetnames or META_SHEET not in wb.sheetnames:
        raise NotATemplate()
    meta_ws = wb[META_SHEET]
    meta = {}
    for r in range(1, len(_META_KEYS) + 3):
        k = meta_ws.cell(r, 1).value
        if isinstance(k, str):
            v = meta_ws.cell(r, 2).value
            meta[k] = "" if v is None else str(v)
    if meta.get("template") != TEMPLATE_KIND:
        raise NotATemplate()
    signature = meta.pop("signature", "")
    column_count = len([x for x in meta.get("question_ids", "").split(",") if x])

    ws = wb[MARKS_SHEET]
    has_sets = len([x for x in meta.get("sets", "").split(",") if x]) > 1
    first = FIRST_QUESTION_COL + (1 if has_sets else 0)
    width = first - 1 + column_count
    header = [ws.cell(HEADER_ROW, c).value for c in range(1, width + 2)]
    rows = []
    for values in ws.iter_rows(min_row=FIRST_STUDENT_ROW, max_col=width, values_only=True):
        rows.append(values)
    out = [
        TemplateRow(row=FIRST_STUDENT_ROW + i, sap=v[0], roll=v[1], name=v[2], cells=list(v[first - 1:width]),
                    set_label=v[SET_COL - 1] if has_sets else None)
        for i, v in enumerate(rows)
    ]
    return ReadTemplate(meta=meta, signature=signature, header=header, rows=out)


def signature_ok(read: ReadTemplate, key: str) -> bool:
    return bool(read.signature) and hmac.compare_digest(read.signature, sign(key, read.meta))
