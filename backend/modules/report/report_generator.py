"""
Report Generator — builds a multi-sheet Excel workbook using openpyxl.

Sheets:
  1. CP_Data              — course info, COs, POs, CO-PO mapping matrix
  2. Marks_Data           — raw marks copied from the uploaded Excel
  3. Question_Attainment  — question-level threshold attainment (with formulas)
  4. CO_Attainment        — CO-level weighted attainment (with SUMPRODUCT formulas)
"""

import re
from io import BytesIO
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter


# ── Style constants ──────────────────────────────────────────────

HEADER_FONT = Font(name="Calibri", bold=True, size=12, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
SECTION_FONT = Font(name="Calibri", bold=True, size=11, color="2F5496")
NORMAL_FONT = Font(name="Calibri", size=11)
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)
CENTER = Alignment(horizontal="center", vertical="center")
LEFT_WRAP = Alignment(horizontal="left", vertical="top", wrap_text=True)


def _style_header_row(ws, row, col_start, col_end):
    """Apply header styling to a range of cells in a row."""
    for col in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER
        cell.border = THIN_BORDER


def _style_data_cell(ws, row, col, value=None, number_format=None):
    """Write a value to a cell with standard data styling."""
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = NORMAL_FONT
    cell.alignment = CENTER
    cell.border = THIN_BORDER
    if number_format:
        cell.number_format = number_format
    return cell


# ══════════════════════════════════════════════════════════════════
# SHEET 1: CP_Data
# ══════════════════════════════════════════════════════════════════

def _write_cp_sheet(wb: Workbook, cp_parsed: dict):
    """Sheet 1 — CP_Data: course info, COs, POs, CO-PO mapping matrix."""
    ws = wb.active
    ws.title = "CP_Data"

    row = 1

    # ── Course Code & Name ───────────────────────────────────────
    ws.cell(row=row, column=1, value="Course Code").font = SECTION_FONT
    ws.cell(row=row, column=2, value=cp_parsed.get("course_code", "")).font = NORMAL_FONT
    row += 1

    ws.cell(row=row, column=1, value="Course Name").font = SECTION_FONT
    ws.cell(row=row, column=2, value=cp_parsed.get("course_name", "")).font = NORMAL_FONT
    row += 2

    # ── Course Outcomes ──────────────────────────────────────────
    ws.cell(row=row, column=1, value="Course Outcomes").font = SECTION_FONT
    row += 1

    _style_header_row(ws, row, 1, 2)
    ws.cell(row=row, column=1, value="CO ID")
    ws.cell(row=row, column=2, value="Description")
    row += 1

    for co in cp_parsed.get("course_outcomes", []):
        ws.cell(row=row, column=1, value=co.get("co_id", "")).font = NORMAL_FONT
        ws.cell(row=row, column=1).alignment = CENTER
        ws.cell(row=row, column=1).border = THIN_BORDER

        ws.cell(row=row, column=2, value=co.get("description", "")).font = NORMAL_FONT
        ws.cell(row=row, column=2).alignment = LEFT_WRAP
        ws.cell(row=row, column=2).border = THIN_BORDER
        row += 1

    row += 1

    # ── Program Outcomes ─────────────────────────────────────────
    ws.cell(row=row, column=1, value="Program Outcomes").font = SECTION_FONT
    row += 1

    _style_header_row(ws, row, 1, 2)
    ws.cell(row=row, column=1, value="PO ID")
    ws.cell(row=row, column=2, value="Description")
    row += 1

    for po in cp_parsed.get("program_outcomes", []):
        ws.cell(row=row, column=1, value=po.get("po_id", "")).font = NORMAL_FONT
        ws.cell(row=row, column=1).alignment = CENTER
        ws.cell(row=row, column=1).border = THIN_BORDER

        ws.cell(row=row, column=2, value=po.get("description", "")).font = NORMAL_FONT
        ws.cell(row=row, column=2).alignment = LEFT_WRAP
        ws.cell(row=row, column=2).border = THIN_BORDER
        row += 1

    row += 1

    # ── CO-PO Mapping Matrix ─────────────────────────────────────
    co_po_mapping = cp_parsed.get("co_po_mapping", {})

    ws.cell(row=row, column=1, value="CO-PO Mapping Matrix").font = SECTION_FONT
    row += 1

    # Collect all PO ids across all COs and sort them
    all_po_ids = set()
    for mapping in co_po_mapping.values():
        if isinstance(mapping, dict):
            all_po_ids.update(mapping.keys())

    def _num_sort_key(id_str):
        m = re.search(r'\d+', id_str)
        return int(m.group()) if m else 0

    sorted_pos = sorted(all_po_ids, key=_num_sort_key)

    if not sorted_pos:
        ws.cell(row=row, column=1, value="No CO-PO mapping data found.").font = NORMAL_FONT
        row += 1
    else:
        ws.cell(row=row, column=1, value="CO \\ PO")
        _style_header_row(ws, row, 1, 1 + len(sorted_pos))
        for i, po_id in enumerate(sorted_pos):
            ws.cell(row=row, column=2 + i, value=po_id)
        row += 1

        sorted_cos = sorted(co_po_mapping.keys(), key=_num_sort_key)

        for co_id in sorted_cos:
            ws.cell(row=row, column=1, value=co_id).font = Font(name="Calibri", bold=True, size=11)
            ws.cell(row=row, column=1).alignment = CENTER
            ws.cell(row=row, column=1).border = THIN_BORDER

            mapping = co_po_mapping[co_id]
            for i, po_id in enumerate(sorted_pos):
                val = mapping.get(po_id, "-") if isinstance(mapping, dict) else "-"
                cell = ws.cell(row=row, column=2 + i, value=val)
                cell.font = NORMAL_FONT
                cell.alignment = CENTER
                cell.border = THIN_BORDER
            row += 1

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 80


# ══════════════════════════════════════════════════════════════════
# SHEET 2: Marks_Data
# ══════════════════════════════════════════════════════════════════

def _write_marks_sheet(wb: Workbook, marks_content: bytes):
    """Sheet 2 — Marks_Data: copy the uploaded marks Excel preserving rows/columns."""
    ws = wb.create_sheet(title="Marks_Data")

    try:
        source_wb = load_workbook(BytesIO(marks_content), data_only=True)

        current_row = 1

        for sheet_idx, sheet_name in enumerate(source_wb.sheetnames):
            source_ws = source_wb[sheet_name]

            # Write sheet name header if there are multiple sheets
            if len(source_wb.sheetnames) > 1:
                header_cell = ws.cell(row=current_row, column=1, value=f"--- Sheet: {sheet_name} ---")
                header_cell.font = SECTION_FONT
                current_row += 1

            # Copy all rows from source sheet
            for source_row in source_ws.iter_rows(values_only=True):
                for col_idx, value in enumerate(source_row, 1):
                    cell = ws.cell(row=current_row, column=col_idx, value=value)
                    cell.font = NORMAL_FONT
                    cell.border = THIN_BORDER
                current_row += 1

            # Add a gap between sheets
            if sheet_idx < len(source_wb.sheetnames) - 1:
                current_row += 1

        source_wb.close()

    except Exception as e:
        ws.cell(row=1, column=1, value=f"Error reading marks file: {e}").font = NORMAL_FONT


# ══════════════════════════════════════════════════════════════════
# SHEET 3: Attainment (combined question & CO summaries)
# ══════════════════════════════════════════════════════════════════

def _write_attainment_sheet(wb: Workbook, question_attainment: list, co_attainment: list):
    """
    Sheet 3 — Attainment: Combined sheet for Question and CO attainment.
    
    Contains two sections:
      1. Question Attainment (top)
      2. CO Attainment Summary (bottom, formula-driven)
    """
    ws = wb.create_sheet(title="Attainment")

    # ── Section 1: Question Attainment ──
    ws.cell(row=1, column=1, value="Question Attainment").font = SECTION_FONT
    
    qa_headers = [
        "Question No",            # A
        "Resolution Type",        # B
        "CO",                     # C
        "Max Marks",              # D
        "Threshold Marks",        # E
        "Students Above Threshold",  # F
        "Total Students",         # G
        "Attainment (%)",         # H
    ]

    _style_header_row(ws, 2, 1, len(qa_headers))
    for col_idx, header in enumerate(qa_headers, 1):
        ws.cell(row=2, column=col_idx, value=header)

    qa_start_row = 3
    qa_last_row = qa_start_row - 1
    
    if question_attainment:
        for i, entry in enumerate(question_attainment):
            row = qa_start_row + i
            qa_last_row = row

            _style_data_cell(ws, row, 1, entry.get("question_no", ""))
            _style_data_cell(ws, row, 2, entry.get("resolution_type", ""))
            _style_data_cell(ws, row, 3, entry.get("co", ""))
            _style_data_cell(ws, row, 4, entry.get("max_marks", 0))
            _style_data_cell(ws, row, 5, f"=0.4*D{row}")
            _style_data_cell(ws, row, 6, entry.get("students_above_threshold", 0))
            _style_data_cell(ws, row, 7, entry.get("total_students", 0))
            _style_data_cell(ws, row, 8, f"=IF(G{row}=0,0,(F{row}/G{row})*100)", number_format="0.0")
    else:
        qa_last_row = qa_start_row
        ws.cell(row=qa_start_row, column=1, value="No question-level attainment data available.").font = NORMAL_FONT

    # Auto-width columns for QA section
    col_widths = [15, 18, 10, 12, 16, 26, 15, 16]
    for idx, width in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    # ── Section 2: CO Attainment Summary ──
    # Place it 3 rows below the last question row
    co_start_row = qa_last_row + 3
    
    ws.cell(row=co_start_row, column=1, value="CO Attainment Summary").font = SECTION_FONT
    co_header_row = co_start_row + 1
    
    _style_header_row(ws, co_header_row, 1, 2)
    ws.cell(row=co_header_row, column=1, value="CO")
    ws.cell(row=co_header_row, column=2, value="Weighted Attainment (%)")
    
    co_data_start_row = co_header_row + 1

    if co_attainment:
        use_formulas = bool(question_attainment and len(question_attainment) > 0)
        
        for i, entry in enumerate(co_attainment):
            row = co_data_start_row + i
            _style_data_cell(ws, row, 1, entry.get("co", ""))

            if use_formulas:
                rng_c = f"$C${qa_start_row}:$C${qa_last_row}"
                rng_d = f"$D${qa_start_row}:$D${qa_last_row}"
                rng_h = f"$H${qa_start_row}:$H${qa_last_row}"
                
                formula = (
                    f"=IFERROR("
                    f"SUMPRODUCT("
                    f"({rng_c}=A{row})"
                    f"*{rng_d}"
                    f"*{rng_h}"
                    f")"
                    f"/"
                    f"SUMPRODUCT("
                    f"({rng_c}=A{row})"
                    f"*{rng_d}"
                    f")"
                    f",0)"
                )
                _style_data_cell(ws, row, 2, formula, number_format="0.0")
            else:
                _style_data_cell(ws, row, 2, entry.get("attainment_pct", 0), number_format="0.0")
    else:
        ws.cell(row=co_data_start_row, column=1, value="No CO data.").font = NORMAL_FONT


# ══════════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════════

def generate_report(
    cp_parsed: dict,
    marks_content: bytes,
    co_attainment: list,
    question_attainment: list = None,
) -> bytes:
    """
    Build the Attainment_Report.xlsx workbook in memory.

    Sheet order:
      1. CP_Data
      2. Marks_Data
      3. Attainment  (single sheet with formula-driven summaries)

    Args:
        cp_parsed:            Parsed CP data dict.
        marks_content:        Raw bytes of the uploaded marks Excel file.
        co_attainment:        List of dicts [{"co": "CO1", "attainment_pct": 72.5}, ...]
        question_attainment:  List of question-level attainment dicts.

    Returns:
        bytes — the complete .xlsx file content.
    """
    if question_attainment is None:
        question_attainment = []

    wb = Workbook()

    # Sheet 1: CP_Data
    _write_cp_sheet(wb, cp_parsed)

    # Sheet 2: Marks_Data
    _write_marks_sheet(wb, marks_content)

    # Sheet 3: Attainment
    _write_attainment_sheet(wb, question_attainment, co_attainment)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
