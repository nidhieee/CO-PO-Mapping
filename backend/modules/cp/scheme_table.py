"""The course policy's evaluation-scheme table, read by code (M3.4, P0-7,
NEW-18, DEC-113): the LLM is only the fallback when no table is found.

Pure functions, no database and no LLM: the table is one of the pdfplumber
tables `cp_extractor.extract_cp` already returns. The layouts it reads:

    | Internal Continuous Assessment (ICA) (50 Marks)                      |  <- top row
    |       | Class Tests (20 Marks) |      | Term-work (30 Marks) |  |   |  <- group row(s)
    | Assessment Component | Class Test-1 | Class Test-2 | Tutorial | … |  <- component row
    | Marks                | 10           | 10           | 10       | … |  <- marks row

(DM), or with the top row holding the label and a TEE column, the
components in the next row and a "Weightage" row of percentages before the
marks (SQA). Each column with a number in the marks row is one component,
never merged with its neighbour (P0-7): its name as printed (a word broken
across lines in a narrow cell is joined again when the joined word is in
the document), its marks, its **group** — the nearest labelled header cell
above it below the top row ("Class Tests", "Term-work"; marks in brackets
dropped) — and its **top** (ICA / TEE). pdfplumber writes a merged cell as
its text followed by None cells, so a header cell spans to the right over
None; an empty top cell over a component with marks continues the span on
its left (SQA's last ICA column).

  * read_scheme_table(tables, raw_text="") -> {"page", "rows"} or None:
    rows in the stored assessment_scheme shape — {"assessment_type" (name
    as printed), "weightage" ("10 marks"), "rules" (""), "group"} per
    component, then the ICA total ("50 marks") and the TEE ("100 marks
    scaled to 50") when they are stated, which make no card (DEC-91,
    DEC-95). The TEE comes from the table's TEE column, else from the text
    ("Term End Examination (TEE) – (100 marks scaled down to 50)").
  * Types are not stored: they come from the name by the rules every
    scheme row uses (assessment_scheme.map_assessment_type).
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Optional

_NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*$")
_MARKS_LABEL = re.compile(r"^\s*(?:max(?:imum)?\.?\s*)?marks?\s*$", re.IGNORECASE)
_PERCENT = re.compile(r"^\s*\d+(?:\.\d+)?\s*%\s*$")
_COMPONENT_LABEL = re.compile(r"assessment\s*components?|components?|assessment\s*tools?", re.IGNORECASE)
_ICA = re.compile(r"\bica\b|internal\s+continuous\s+assessment", re.IGNORECASE)
_TEE = re.compile(r"\btee\b|term[\s-]*end|end[\s-]*sem|semester[\s-]*end", re.IGNORECASE)
_BRACKET_MARKS = re.compile(r"\(\s*(\d+(?:\.\d+)?)\s*marks?\s*\)", re.IGNORECASE)
_SCALED = re.compile(r"scaled?\s*(?:down\s*)?to\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_TEE_TEXT = re.compile(
    r"(Term\s*End\s*Exam(?:ination)?\s*\(\s*TEE\s*\)|\bTEE\b)\W{0,6}\(?\s*(\d+(?:\.\d+)?)\s*marks?"
    r"(?:\s*scaled\s*(?:down\s*)?to\s*(\d+(?:\.\d+)?))?",
    re.IGNORECASE,
)
_WORD = re.compile(r"[A-Za-z]+")


def _cell(value: Any) -> Optional[str]:
    """None stays None (a merged cell's continuation); text is kept raw."""
    return None if value is None else str(value)


def _flat(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _number(text: Optional[str]) -> Optional[str]:
    match = _NUMBER.match(text or "")
    if not match:
        return None
    value = match.group(1)
    return value.lstrip("0") or "0" if "." not in value else value


def vocabulary(text: str) -> set[str]:
    """The document's words, lower case: used to join a word broken across
    lines in a narrow cell ("Particip" + "ation")."""
    return {w.lower() for w in _WORD.findall(text or "")}


def printed_name(cell: Optional[str], words: Optional[set] = None) -> str:
    """A cell's text on one line, as printed: "Class\\nTest-\\n2" ->
    "Class Test-2", "Particip\\nation" -> "Participation" (when the document
    has that word), "writing\\n)" -> "writing)"."""
    lines = [line.strip() for line in (cell or "").split("\n") if line.strip()]
    out = ""
    for line in lines:
        if not out:
            out = line
            continue
        head = re.search(r"([A-Za-z]+)$", out)
        tail = re.match(r"([a-z]+)", line)
        if out.endswith("-"):
            out += line
        elif line[0] in ")]," or out[-1] in "([":
            out += line
        elif head and tail and words and (head.group(1) + tail.group(1)).lower() in words:
            # The broken half is often a "word" too: the PDF's text layer breaks it the same way
            out += line
        else:
            out += " " + line
    return _flat(out)


def _label(text: Optional[str]) -> str:
    """A header cell without its marks: "Class Tests (20 Marks)" -> "Class Tests"."""
    flat = _flat(text)
    flat = _BRACKET_MARKS.sub("", flat)
    flat = re.sub(r"\(\s*marks?\s*scaled[^)]*\)", "", flat, flags=re.IGNORECASE)
    return _flat(flat).strip(" -–:")


def _spans(row: list[Optional[str]]) -> list[Optional[str]]:
    """Each column's header text: a cell's own text, or the text of the
    merged cell it continues (None cells to its right)."""
    out: list[Optional[str]] = []
    current: Optional[str] = None
    for value in row:
        if value is None:
            out.append(current)
        else:
            current = value if _flat(value) else None
            out.append(current)
    return out


def _is_marks_row(row: list[Optional[str]]) -> bool:
    labels = [v for v in row if v is not None and _flat(v) and not _number(v)]
    numbers = [v for v in row if _number(v)]
    return len(numbers) >= 2 and len(labels) <= 1 and (not labels or bool(_MARKS_LABEL.match(_flat(labels[0]))))


def _grid(table: list[list[Any]], words: set) -> Optional[dict]:
    rows = [[_cell(v) for v in row] for row in table if row]
    if len(rows) < 2:
        return None
    width = max(len(r) for r in rows)
    rows = [r + [None] * (width - len(r)) for r in rows]
    marks_at = next((i for i, r in enumerate(rows) if _is_marks_row(r)), None)
    if marks_at is None or marks_at == 0:
        return None
    columns = [j for j, v in enumerate(rows[marks_at]) if _number(v)]
    # The component row: the nearest row above with a name over most columns
    # (a "Weightage" row of percentages is skipped)
    comp_at = None
    for i in range(marks_at - 1, -1, -1):
        cells = [rows[i][j] for j in columns]
        if all(_PERCENT.match(c or "") or not _flat(c) for c in cells):
            continue
        named = [c for c in cells if _flat(c) and not _number(c) and not _PERCENT.match(c or "")]
        if len(named) >= max(2, len(columns) - 1):
            comp_at = i
            break
    if comp_at is None:
        return None
    headers = rows[:comp_at]
    text = " ".join(_flat(v) for r in rows[:comp_at + 1] for v in r if v)
    has_label = any(_COMPONENT_LABEL.search(_flat(v)) for r in rows[:comp_at + 1] for v in r if v)
    if not (has_label or _ICA.search(text)):
        return None
    # The top row: the first header row naming the ICA or the TEE
    top_at = next((i for i, r in enumerate(headers) if any(_ICA.search(_flat(v)) or _TEE.search(_flat(v))
                                                            for v in r if v)), None)
    spans = [_spans(r) for r in headers]
    if top_at is not None:
        # An empty top cell over a component with marks continues the span on its left
        top = spans[top_at]
        for j in columns:
            if top[j] is None and j > 0:
                top[j] = top[j - 1]
    components = []
    for j in columns:
        name = printed_name(rows[comp_at][j], words)
        if not name:
            continue
        group = None
        for i in range(len(headers) - 1, -1, -1):
            if i == top_at:
                continue
            label = _label(spans[i][j])
            if label and not _COMPONENT_LABEL.fullmatch(label):
                group = label
                break
        top_text = _flat(spans[top_at][j]) if top_at is not None else ""
        components.append({"name": name, "marks": _number(rows[marks_at][j]), "group": group,
                           "top": "TEE" if _TEE.search(top_text) and not _ICA.search(top_text) else "ICA"})
    if len(components) < 2:
        return None
    # Header cells over no component: the ICA total and a TEE column
    totals = []
    if top_at is not None:
        seen = set()
        for value in headers[top_at]:
            flat = _flat(value)
            if not flat or flat in seen or _COMPONENT_LABEL.fullmatch(flat):
                continue
            seen.add(flat)
            if _ICA.search(flat) or _TEE.search(flat):
                totals.append(flat)
    return {"components": components, "totals": totals}


def _total_row(header: str) -> Optional[dict]:
    """"ICA (50 Marks) (Marks scaled to 50)" -> {"assessment_type": "ICA",
    "weightage": "50 marks"}; "TEE (100 marks) (Marks scaled to 50)" ->
    {"TEE", "100 marks scaled to 50"}."""
    marks = _BRACKET_MARKS.search(header) or re.search(r"(\d+(?:\.\d+)?)\s*marks?", header, re.IGNORECASE)
    if not marks:
        return None
    name = _label(header)
    name = re.sub(r"\(\s*\d+(?:\.\d+)?\s*marks?\s*\)?", "", name, flags=re.IGNORECASE)
    name = _flat(re.sub(r"\(\s*\)", "", name)).strip(" -–:") or ("TEE" if _TEE.search(header) else "ICA")
    weightage = f"{_number(marks.group(1))} marks"
    scaled = _SCALED.search(header)
    if scaled and _TEE.search(header) and not _ICA.search(header):
        weightage += f" scaled to {_number(scaled.group(1))}"
    return {"assessment_type": name, "weightage": weightage, "rules": "", "group": None}


def tee_from_text(raw_text: str) -> Optional[dict]:
    """The TEE as the text states it, e.g. "Term End Examination (TEE) –
    (100 marks scaled down to 50)"."""
    for match in _TEE_TEXT.finditer(raw_text or ""):
        name = _flat(match.group(1))
        weightage = f"{_number(match.group(2))} marks"
        if match.group(3):
            weightage += f" scaled to {_number(match.group(3))}"
        return {"assessment_type": name, "weightage": weightage, "rules": "", "group": None}
    return None


def read_scheme_table(tables: Iterable[dict], raw_text: str = "") -> Optional[dict]:
    """`tables`: extract_cp's [{"page", "tables": [[[cell]]]}]. The first
    evaluation-scheme table as {"page", "rows"} (see the module docstring),
    or None when there is none (the LLM step runs instead)."""
    words = vocabulary(raw_text)
    for entry in tables or []:
        for table in entry.get("tables") or []:
            grid = _grid(table, words)
            if grid is None:
                continue
            rows = [
                {"assessment_type": c["name"], "weightage": f"{c['marks']} marks" if c["marks"] else "",
                 "rules": "", "group": c["group"]}
                for c in grid["components"] if c["top"] != "TEE"
            ]
            totals = [r for r in (_total_row(h) for h in grid["totals"]) if r]
            ica = [r for r in totals if not _TEE.search(r["assessment_type"]) or _ICA.search(r["assessment_type"])]
            tee = [r for r in totals if r not in ica]
            rows += ica[:1]
            rows += tee[:1] or [r for r in [tee_from_text(raw_text)] if r]
            return {"page": entry.get("page"), "rows": rows}
    return None
