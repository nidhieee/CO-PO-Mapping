import json
import re


def _normalize_cell(cell) -> str:
    """Cleans a raw table cell for both detection and display.

    Handles the many ways different universities' Course Policy PDFs
    render PO/PSO labels: 'PO1', 'PO 1', 'PO-1', or split across a line
    break as 'PO-\\n1'. Any of these normalize to 'PO1' / 'PSO1'. Cells
    that aren't PO/PSO labels (data values, other headers) are just
    whitespace-cleaned and returned as-is, so numeric strengths (1/2/3),
    letter grades (L/M/H), or any other convention pass through untouched
    for the LLM to interpret semantically.
    """
    if cell is None:
        return ""
    text = str(cell).replace("\n", " ").strip()
    text = re.sub(r"\s+", " ", text)

    m = re.fullmatch(r"(PSO|PO)\s*-?\s*(\d+)", text, re.IGNORECASE)
    if m:
        return f"{m.group(1).upper()}{m.group(2)}"

    return text


def _is_co_po_matrix_table(table: list) -> bool:
    """A real CO-PO mapping matrix has a header row with several PO#/PSO#
    column labels (e.g. PO1, PO2 ... PO12, PSO1, PSO2), regardless of
    whether the source PDF wrote them as 'PO1', 'PO-1', or 'PO-\\n1'.
    Other tables in the document (PO/PSO description lists, assessment
    tables, tutorial plans) do NOT have this — even when some of them
    also contain 'CO-1'-style row labels, which is what makes them easy
    to confuse with the real matrix if we only check for CO labels.
    """
    po_header_hits = 0
    for row in table:
        hits_in_row = sum(
            1 for cell in row
            if cell and re.fullmatch(r"(PO|PSO)\d+", _normalize_cell(cell), re.IGNORECASE)
        )
        po_header_hits = max(po_header_hits, hits_in_row)
    return po_header_hits >= 3


def find_co_po_tables(tables: list) -> list:
    """Filters extracted tables down to only the one(s) that look like an
    actual CO-PO mapping matrix, discarding unrelated tables that would
    otherwise add noise (or get confused with the real matrix)."""
    relevant = []
    for entry in tables:
        page = entry.get("page")
        for t_idx, table in enumerate(entry.get("tables", []), start=1):
            if _is_co_po_matrix_table(table):
                relevant.append({"page": page, "table_index": t_idx, "table": table})
    return relevant


def format_tables(tables: list) -> str:
    """Renders the CO-PO matrix as a compact, pre-aligned list of only the
    populated (CO, PO/PSO, raw_value) pairs - e.g. 'CO1: PO6 = L' - instead
    of dumping the raw wide grid as pipe-delimited text.

    This replaces an earlier version that rendered the full grid (including
    every blank cell) as text and asked the LLM to visually match values to
    column headers itself. Testing showed that failed even when the correct
    table was found: a real matrix can flatten to 40+ columns per row once
    merged header cells are split out, nearly all blank, with one real value
    buried among dozens of empty ones. A 7B local model reliably lost track
    of column position across a row that wide and fabricated a plausible-
    looking but entirely wrong dense mapping instead. Resolving the column
    alignment here in code (extract_matrix_pairs) removes that failure mode;
    the LLM only has to convert each raw value's notation (L/M/H, numbers,
    checkmarks) into the integer scale, not locate it.
    """
    pairs = extract_matrix_pairs(tables)

    if not pairs:
        return "(No CO-PO mapping table was found among the extracted tables.)"

    by_co = {}
    for p in pairs:
        by_co.setdefault(p["co"], []).append(f'{p["po"]} = {p["raw_value"]}')

    lines = []
    for co_id in sorted(by_co, key=lambda c: int(re.sub(r"\D", "", c) or 0)):
        lines.append(f"{co_id}: " + ", ".join(by_co[co_id]))
    return "\n".join(lines)


def _find_header_row(table: list) -> list:
    """Returns the row with the most PO/PSO header hits — the true header
    row of the matrix. Needed because some documents split a "Mapping of
    COs to POs & PSOs" label across several rows above or below the real
    header row, and those decoy rows must not be mistaken for it."""
    best_row, best_hits = [], -1
    for row in table:
        hits = sum(
            1 for cell in row
            if cell and re.fullmatch(r"(PO|PSO)\d+", _normalize_cell(cell), re.IGNORECASE)
        )
        if hits > best_hits:
            best_hits, best_row = hits, row
    return best_row


def _forward_fill_column_headers(header_row: list) -> dict:
    """Maps column index -> PO/PSO label using forward-fill.

    Many Course Policy PDFs render each PO/PSO header as a single merged
    cell spanning several sub-columns (e.g. a "PO1" header 3 columns wide).
    After table extraction, the label text only survives in the first of
    those sub-columns; the rest come back as None/blank. Forward-filling
    means every column under a given header - not just the first - resolves
    to the correct PO/PSO id, regardless of how many sub-columns a PDF's
    layout happens to split that header into.
    """
    labels = {}
    current = None
    for idx, cell in enumerate(header_row):
        norm = _normalize_cell(cell)
        if re.fullmatch(r"(PO|PSO)\d+", norm, re.IGNORECASE):
            current = norm.upper()
        labels[idx] = current
    return labels


def extract_matrix_pairs(tables: list) -> list:
    """Deterministically extracts (co_id, po_or_pso_id, raw_value) triples
    from the detected CO-PO matrix table(s), using each cell's actual
    column position rather than asking an LLM to count columns across a
    wide, mostly-blank flattened table as text.

    This matters because testing showed that even when find_co_po_tables()
    correctly identified the real matrix, handing the LLM a ~45-column
    pipe-delimited row full of blanks (one real value buried among dozens
    of blank cells) led it to fabricate a plausible-looking but entirely
    wrong dense mapping - it isn't reliable at precise column counting.
    Resolving the (CO, PO/PSO) pairing here in code removes that failure
    mode entirely; the LLM is then only asked to convert each raw cell
    value (L/M/H, numbers, checkmarks, etc.) into the 1/2/3 integer scale,
    which is a much simpler task it's actually good at.
    """
    pairs = []
    seen = set()

    for entry in find_co_po_tables(tables):
        table = entry["table"]
        header_row = _find_header_row(table)
        column_labels = _forward_fill_column_headers(header_row)

        for row in table:
            if row is header_row:
                continue

            # Find the CO id in this row, wherever it lands - some documents'
            # extracted tables shift it between column 0 and column 1 from
            # row to row, depending on how the PDF's cells were merged.
            co_id = None
            co_col_idx = None
            for idx, cell in enumerate(row):
                text = str(cell).replace("\n", " ").strip() if cell else ""
                m = re.fullmatch(r"CO\s*-?\s*(\d+)", text, re.IGNORECASE)
                if m:
                    co_id = f"CO{m.group(1)}"
                    co_col_idx = idx
                    break

            if not co_id:
                continue

            for idx, cell in enumerate(row):
                if idx == co_col_idx:
                    continue
                label = column_labels.get(idx)
                if not label:
                    continue
                text = str(cell).replace("\n", " ").strip() if cell else ""
                if not text:
                    continue

                key = (co_id, label)
                if key in seen:
                    continue
                seen.add(key)
                pairs.append({"co": co_id, "po": label, "raw_value": text})

    return pairs


def build_mapping_prompt(raw_text: str, tables: list = None) -> str:
    """Builds the prompt for extracting CO-PO mappings only.

    Only the table(s) identified as the actual CO-PO matrix are included
    (see find_co_po_tables). If none are found, the model is explicitly
    told to return an empty object rather than guessing a mapping from
    the CO/PO descriptions alone — this prevents the fabrication failure
    mode where the model invents a plausible-looking but entirely wrong
    mapping when it isn't given real table data.
    """

    schema = {
        "co_po_mapping": {
            "CO1": {
                "PO1": 0
            }
        }
    }

    tables_text = format_tables(tables or [])
    table_found = tables_text != "(No CO-PO mapping table was found among the extracted tables.)"

    return f"""
You are an AI system that extracts the CO-PO mapping matrix from an academic Course Policy document.

Your task is to extract ONLY the Course Outcome to Program Outcome mapping.

Field definitions:
- co_po_mapping: an object whose keys are CO identifiers (e.g. CO1, CO2) and whose values are objects.
- Each nested object maps PO/PSO identifiers (e.g. PO1, PO2, PSO1) to a mapping strength.
- Mapping strength is always represented in the output as an integer: 1 (low), 2 (medium), or 3 (high).

Handling different strength notations:
Different Course Policy documents represent mapping strength differently. The EXTRACTED TABLE below may use:
- Numbers directly (1, 2, 3)
- Letters (L = Low = 1, M = Medium = 2, H = High = 3)
- The words "Low"/"Medium"/"High" spelled out
- Symbols such as a checkmark or "X" indicating a mapping exists but no strength is specified — in that case, use 2 (medium) as a reasonable default, unless the document's own legend says otherwise.
Always check the document text for a legend explaining its own convention (e.g. "H - High mapping, M - Medium mapping, L - Low mapping") and follow that legend if present. Always convert whatever notation is used into the integer scale 1/2/3 in your output — never output letters or words.

Rules:
1. Extract only the CO-PO mapping. Do not extract Course Objectives, Course Outcomes, assessment details, references, teaching methodology, or any other sections.
2. The EXTRACTED TABLE(S) section below has already been identified as the CO-PO mapping matrix, and each line has already been aligned to its correct CO and PO/PSO column - you do not need to figure out which column a value belongs to. Each line shows one CO and all of its populated PO/PSO values, e.g. "CO1: PO6 = L, PO9 = H". Only the cells that had a value in the original table are listed; every PO/PSO not shown for a given CO was blank in the source and must NOT appear in your output for that CO.
3. For each CO listed, convert every one of its shown raw values into the integer scale and include all of them - do not drop any that were given to you, and do not add any that weren't.
4. Include only CO entries that have at least one mapped PO/PSO value. Do not invent a value for a blank cell.
5. If the EXTRACTED TABLE(S) section says no table was found, return an empty co_po_mapping object. Do NOT attempt to infer, guess, or construct a plausible-looking mapping from the CO and PO descriptions in the document text — an empty result is correct and expected in that case, and fabricating one is a serious error.
6. Do not include markdown, explanations, or summaries.
7. Return exactly one JSON object.

==================== EXTRACTED TABLE(S) ====================
(Table found: {table_found})

{tables_text}

==================== DOCUMENT TEXT (context only) ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY this JSON structure:

{json.dumps(schema, indent=2)}
"""