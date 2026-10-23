"""The CO-PO mapping table of a course policy, read by code (M3.5, QF-5,
NEW-04, NEW-05, DEC-114): the LLM "CO-PO mapping" call runs only when no
table is read.

Pure functions, no database and no LLM, on the pdfplumber tables
`cp_extractor.extract_cp` already returns, found with the existing helpers
of prompts/mapping_prompt.py (a header row of PO / PSO codes written "PO1",
"PO-1" or "PO-\\n1"; merged headers forward-filled over their spacer columns).

  * Rows start with a CO code ("CO-1", "CO1"). Some rows come out shifted:
    pdfplumber puts an empty cell before "CO-3" (SQA), moving every value
    of that row one column right. A row's offset is where its CO label sits
    minus where the CO labels normally sit (the leftmost); each value is
    read at its column minus that offset.
  * Values: digits 1–3, or letters L / M / H (always L = 1, M = 2, H = 3);
    empty or "-" = no link. Any other value -> the table is not read (the
    LLM, which knows ticks and words, reads it).
  * The legend, from the text: "Mapping Levels: 3: high, 2: medium, 1: low"
    (standard), "M- Medium mapping H- High mapping L-Low mapping" (letters),
    "1- High, 2-Medium, 3-Low" (reversed: digits converted 1 <-> 3). Digits
    and no legend: read as standard (3 = High) and flagged for the review.
  * Cells under PSO columns are returned like PO cells, as before (whether a
    PSO is kept is decided where the PSOs are saved; unchanged in M3.5).

read_mapping_table(tables, raw_text) -> {"page", "co_po_mapping": {"CO1":
{"PO1": 3}}, "cells": [{"co", "target", "raw_value", "strength"}], "legend":
{"status": "standard" | "reversed" | "missing" | "letters", "text"}} or None
when no table is found or no CO row has a value.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from modules.cp.prompts.mapping_prompt import _find_header_row, _normalize_cell, find_co_po_tables

_CO = re.compile(r"^\s*CO\s*[-‐–_.]?\s*0*(\d+)\s*$", re.IGNORECASE)
_CODE = re.compile(r"^(PO|PSO)\d+$", re.IGNORECASE)
_LETTERS = {"L": 1, "M": 2, "H": 3}
_EMPTY = {"", "-", "–", "—", "nil", "na", "n/a"}

_LEVEL = r"(high|medium|moderate|low)"
_DIGIT_FIRST = re.compile(rf"\b([123])\s*[:=\-–]\s*{_LEVEL}\b", re.IGNORECASE)
_WORD_FIRST = re.compile(rf"\b{_LEVEL}\s*[:=\-–(]\s*([123])\b", re.IGNORECASE)
_LETTER_LEGEND = re.compile(rf"\b([LMH])\s*[:=\-–]\s*{_LEVEL}\b", re.IGNORECASE)


def _text(cell) -> str:
    return re.sub(r"\s+", " ", str(cell or "")).strip()


def _line_of(raw_text: str, start: int, end: int) -> str:
    """The whole line(s) holding a legend match, for provenance and the review."""
    left = raw_text.rfind("\n", 0, start) + 1
    right = raw_text.find("\n", end)
    return _text(raw_text[left:right if right != -1 else len(raw_text)])


def read_legend(raw_text: str) -> dict:
    """{"digits": "standard" | "reversed" | None, "letters": bool, "text"}:
    how the document says its levels read."""
    text = raw_text or ""
    high = low = None
    lines: list[str] = []
    for m in _DIGIT_FIRST.finditer(text):
        level, number = m.group(2).lower(), int(m.group(1))
        high = number if level == "high" and high is None else high
        low = number if level == "low" and low is None else low
        lines.append(_line_of(text, m.start(), m.end()))
    for m in _WORD_FIRST.finditer(text):
        level, number = m.group(1).lower(), int(m.group(2))
        high = number if level == "high" and high is None else high
        low = number if level == "low" and low is None else low
        lines.append(_line_of(text, m.start(), m.end()))
    digits = None
    if high == 3 or low == 1:
        digits = "standard"
    elif high == 1 or low == 3:
        digits = "reversed"
    letter_lines = [_line_of(text, m.start(), m.end()) for m in _LETTER_LEGEND.finditer(text)
                    if _LETTERS.get(m.group(1).upper()) and m.group(2).lower()[0] == m.group(1).lower()]
    shown = list(dict.fromkeys(lines if digits else letter_lines))
    return {"digits": digits, "letters": bool(letter_lines), "text": " ".join(shown) or None}


def _value(raw: str) -> Optional[tuple[str, int]]:
    """("digit" | "letter", level) for a cell, None when empty; raises
    ValueError for anything else."""
    text = _text(raw)
    if text.lower() in _EMPTY:
        return None
    if text in ("1", "2", "3"):
        return "digit", int(text)
    if text.upper() in _LETTERS:
        return "letter", _LETTERS[text.upper()]
    raise ValueError(text)


def _grid(table: list[list]) -> Optional[list[dict]]:
    """[{"co", "target", "raw_value", "kind", "level"}] of one matrix table;
    None when a value is not one of the forms read here."""
    header = _find_header_row(table)
    labels = {i: _normalize_cell(c).upper() for i, c in enumerate(header) if _CODE.match(_normalize_cell(c))}
    if not labels:
        return None
    rows = []
    for row in table:
        if row is header:
            continue
        at = next((i for i, c in enumerate(row) if _CO.match(_text(c))), None)
        if at is not None:
            rows.append((row, at, f"CO{int(_CO.match(_text(row[at])).group(1))}"))
    if not rows:
        return None
    home = min(at for _, at, _ in rows)
    first_label = min(labels)
    cells, seen = [], set()
    for row, at, co in rows:
        offset = at - home
        for i, raw in enumerate(row):
            if i == at or raw is None:
                continue
            j = i - offset
            if j < first_label:
                continue
            # The header code of column j: its own, else the merged header it sits under
            target = labels.get(j) or labels[max(k for k in labels if k <= j)]
            try:
                value = _value(raw)
            except ValueError:
                return None
            if value is None or (co, target) in seen:
                continue
            seen.add((co, target))
            cells.append({"co": co, "target": target, "raw_value": _text(raw), "kind": value[0], "level": value[1]})
    return cells


def read_mapping_table(tables: Iterable[dict], raw_text: str = "") -> Optional[dict]:
    for entry in find_co_po_tables(list(tables or [])):
        cells = _grid(entry["table"])
        if not cells:
            continue
        legend = read_legend(raw_text)
        digits = any(c["kind"] == "digit" for c in cells)
        if not digits:
            status = "letters"
        else:
            status = legend["digits"] or "missing"
        mapping: dict = {}
        out_cells = []
        for c in cells:
            strength = c["level"]
            if c["kind"] == "digit" and status == "reversed":
                strength = 4 - strength
            mapping.setdefault(c["co"], {})[c["target"]] = strength
            out_cells.append({"co": c["co"], "target": c["target"], "raw_value": c["raw_value"], "strength": strength})
        return {
            "page": entry.get("page"), "co_po_mapping": mapping, "cells": out_cells,
            "legend": {"status": status, "text": legend["text"]},
        }
    return None
