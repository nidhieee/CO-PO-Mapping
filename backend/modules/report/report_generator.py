"""
Report Generator — builds a multi-sheet Excel workbook using openpyxl.

Sheets:
  1. CP_Data       — course info, COs, POs, CO-PO mapping matrix
  2. Marks_Data    — raw marks copied from the uploaded Excel
  3. CO_Attainment — CO-level attainment percentages
"""

from io import BytesIO
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side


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

    # Sort POs numerically (PO1, PO2, ... PO12)
    def po_sort_key(po_id):
        import re
        m = re.search(r'\d+', po_id)
        return int(m.group()) if m else 0

    sorted_pos = sorted(all_po_ids, key=po_sort_key)

    if not sorted_pos:
        ws.cell(row=row, column=1, value="No CO-PO mapping data found.").font = NORMAL_FONT
        row += 1
    else:
        # Header row: CO \ PO, PO1, PO2, ...
        ws.cell(row=row, column=1, value="CO \\ PO")
        _style_header_row(ws, row, 1, 1 + len(sorted_pos))
        for i, po_id in enumerate(sorted_pos):
            ws.cell(row=row, column=2 + i, value=po_id)
        row += 1

        # Sort COs numerically
        def co_sort_key(co_id):
            import re
            m = re.search(r'\d+', co_id)
            return int(m.group()) if m else 0

        sorted_cos = sorted(co_po_mapping.keys(), key=co_sort_key)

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

    # Auto-width for column A and B
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 80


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


def _write_co_attainment_sheet(wb: Workbook, co_attainment: list):
    """Sheet 3 — CO_Attainment: CO-level attainment percentages."""
    ws = wb.create_sheet(title="CO_Attainment")

    # Header
    _style_header_row(ws, 1, 1, 2)
    ws.cell(row=1, column=1, value="CO")
    ws.cell(row=1, column=2, value="Attainment (%)")

    if co_attainment:
        # Pre-compute column mappings for formula generation
        marks_ws = wb["Marks_Data"] if "Marks_Data" in wb.sheetnames else None
        col_mapping = {}
        header_row = 1
        max_row = marks_ws.max_row if marks_ws else 1
        
        if marks_ws:
            all_matched_cols = set()
            for entry in co_attainment:
                for c in entry.get("matched_cols", []):
                    all_matched_cols.add(c)
                    
            import re
            def normalize(s):
                if s is None: return ""
                return re.sub(r'\s+', '', str(s).strip().lower())

            from openpyxl.utils import get_column_letter
            for r in range(1, min(max_row + 1, 21)):
                row_found_cols = False
                for c in range(1, marks_ws.max_column + 1):
                    val = marks_ws.cell(row=r, column=c).value
                    if val:
                        norm_val = normalize(val)
                        for expected_col in all_matched_cols:
                            if normalize(expected_col) == norm_val:
                                col_mapping[expected_col] = get_column_letter(c)
                                row_found_cols = True
                if row_found_cols:
                    header_row = r
                    break

        for i, entry in enumerate(co_attainment):
            row = 2 + i
            ws.cell(row=row, column=1, value=entry.get("co", "")).font = NORMAL_FONT
            ws.cell(row=row, column=1).alignment = CENTER
            ws.cell(row=row, column=1).border = THIN_BORDER

            # Generate formula if we mapped columns successfully
            formulas = []
            for q_col in entry.get("matched_cols", []):
                letter = col_mapping.get(q_col)
                if letter and max_row > header_row:
                    formulas.append(f"AVERAGE(Marks_Data!{letter}{header_row + 1}:{letter}{max_row})")

            if formulas and entry.get("sum_max", 0) > 0:
                formula_str = f"=ROUND(({'+'.join(formulas)}) / {entry['sum_max']} * 100, 2)"
                ws.cell(row=row, column=2, value=formula_str).font = NORMAL_FONT
            else:
                ws.cell(row=row, column=2, value=entry.get("attainment_pct", 0)).font = NORMAL_FONT
                
            ws.cell(row=row, column=2).alignment = CENTER
            ws.cell(row=row, column=2).border = THIN_BORDER
    else:
        ws.cell(row=2, column=1, value="No attainment data computed.").font = NORMAL_FONT

    ws.column_dimensions["A"].width = 15
    ws.column_dimensions["B"].width = 50


def generate_report(
    cp_parsed: dict,
    marks_content: bytes,
    co_attainment: list,
) -> bytes:
    """
    Build the Attainment_Report.xlsx workbook in memory.

    Args:
        cp_parsed:      Parsed CP data dict (course_code, course_name, course_outcomes, etc.)
        marks_content:  Raw bytes of the uploaded marks Excel file.
        co_attainment:  List of dicts [{"co": "CO1", "attainment_pct": 72.5}, ...]

    Returns:
        bytes — the complete .xlsx file content.
    """
    wb = Workbook()

    _write_cp_sheet(wb, cp_parsed)
    _write_marks_sheet(wb, marks_content)
    _write_co_attainment_sheet(wb, co_attainment)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
