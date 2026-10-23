"""The course policy's "Assessments and Mapping to Course Outcomes" table
(§4.4 of the template, M2.4): which COs each assessment component tests.

Pure functions, no database and no LLM: the table is read from the
pdfplumber tables `cp_extractor.extract_cp` already returns, inside the
"Assessment scheme" step, so extraction takes no extra time.

  * read_assessment_co_table(tables) — the first table that is a CO ×
    component grid, either way round (COs as rows and components as
    columns, as the DM course policy prints it, or the other way), with
    ticks written as Y, Yes, ✓, ✔, √, X, * or 1. A CO × PO / PSO grid is
    never one. Returns [{"component", "co_numbers": [1, 2], "page"}] or None.
  * component_key / match_name — names compared loosely: case, punctuation
    and spacing ignored, "CT1" = "CT-1" = "Class Test 1", plurals folded
    ("Tutorials" = "Tutorial"), a name whose words are all in the other
    with the same numbers matches ("Presentation" = "Case Study
    Presentation").
  * build_assessment_co_map(rows, scheme, co_codes) — each table row
    matched to the card it describes (build_assessment_components: a
    "Class Test" row of two tests makes "Class Test 1" and "Class Test 2")
    or, failing that, to a scheme row that makes no card (the TEE); rows
    that match nothing are kept with scheme_index None. Entry shape:
    {"component", "scheme_index", "card", "co_codes", "provenance"}.
  * rematch(map, scheme) — the same matching again after the scheme was
    edited (its rows moved), keeping each entry's COs and provenance.
  * entry_for_card(map, card_name, scheme_index) — the entry of one card.
"""

import difflib
import re
from typing import Any, Iterable, Optional

from modules.cp.assessment_scheme import build_assessment_components

_CO_CELL = re.compile(r"^\s*C\s*[O0]\s*[-‐-―_.:]?\s*0*(\d+)\s*$", re.IGNORECASE)
_OUTCOME_CELL = re.compile(r"^\s*(?:PO|PSO|SO)\s*[-‐-―_.:]?\s*\d+\s*$", re.IGNORECASE)
_TICKS = {"y", "yes", "✓", "✔", "√", "x", "*", "1", "•", "tick", "☑", "✅"}


def _text(cell: Any) -> str:
    return re.sub(r"\s+", " ", str(cell or "")).strip()


def _co_number(cell: Any) -> Optional[int]:
    match = _CO_CELL.match(_text(cell))
    return int(match.group(1)) if match else None


def co_number(code: Any) -> Optional[int]:
    """"CO-1" / "CO 1" / "co1" / "C01" -> 1; None when it is not a CO code."""
    return _co_number(code)


def _is_tick(cell: Any) -> bool:
    return _text(cell).lower() in _TICKS


def _grid(table: list[list[Any]]) -> Optional[list[dict]]:
    """One pdfplumber table as [{"component", "co_numbers"}] when it is a
    CO × component tick grid, else None."""
    rows = [[_text(c) for c in row] for row in table if row]
    if len(rows) < 2:
        return None
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]

    # COs as rows: the first cell of at least two rows is a CO code
    co_rows = [i for i, r in enumerate(rows) if _co_number(r[0]) is not None]
    if len(co_rows) >= 2:
        header = rows[co_rows[0] - 1] if co_rows[0] > 0 else None
        if header is None:
            return None
        components = []
        for col in range(1, width):
            name = header[col]
            if not name or _OUTCOME_CELL.match(name) or _co_number(name) is not None:
                continue
            ticked = sorted({_co_number(rows[i][0]) for i in co_rows if _is_tick(rows[i][col])})
            components.append({"component": name, "co_numbers": ticked})
        return components if any(c["co_numbers"] for c in components) else None

    # Components as rows: a header row (among the first three) with two or more CO codes
    for h in range(min(3, len(rows))):
        co_cols = {col: _co_number(cell) for col, cell in enumerate(rows[h]) if _co_number(cell) is not None}
        if len(co_cols) < 2:
            continue
        components = []
        for r in rows[h + 1:]:
            name = next((cell for col, cell in enumerate(r) if cell and col not in co_cols), "")
            if not name or _OUTCOME_CELL.match(name):
                continue
            ticked = sorted({n for col, n in co_cols.items() if _is_tick(r[col])})
            components.append({"component": name, "co_numbers": ticked})
        return components if any(c["co_numbers"] for c in components) else None
    return None


def read_assessment_co_table(tables: Iterable[dict]) -> Optional[list[dict]]:
    """`tables`: extract_cp's [{"page", "tables": [[[cell]]]}]. The first CO
    × component tick grid as [{"component", "co_numbers", "page"}], or None."""
    for page in tables or []:
        for table in page.get("tables") or []:
            grid = _grid(table)
            if grid:
                return [{**row, "page": page.get("page")} for row in grid]
    return None


# ── Names ───────────────────────────────────────────────────────────────────

_SYNONYMS = {"ct": "class test", "ica": "ica", "tee": "tee", "lab": "lab", "pres": "presentation"}


def component_key(name: Optional[str]) -> str:
    """"Class Test-1" / "CT1" / "class test 1" -> "class test 1"."""
    text = (name or "").lower()
    text = re.sub(r"([a-z])(\d)", r"\1 \2", text)
    text = re.sub(r"(\d)([a-z])", r"\1 \2", text)
    words = []
    for word in re.sub(r"[^a-z0-9]+", " ", text).split():
        word = _SYNONYMS.get(word, word)
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.append(word)
    return " ".join(words)


def _parts(key: str) -> tuple[set, set]:
    words = key.split()
    return {w for w in words if not w.isdigit()}, {w for w in words if w.isdigit()}


def match_name(name: str, candidates: list[str]) -> Optional[int]:
    """Index of the candidate `name` describes, or None (none, or not one clear one)."""
    key = component_key(name)
    if not key:
        return None
    keys = [component_key(c) for c in candidates]
    exact = [i for i, k in enumerate(keys) if k == key]
    if len(exact) == 1:
        return exact[0]
    words, numbers = _parts(key)
    subset = []
    for i, k in enumerate(keys):
        other_words, other_numbers = _parts(k)
        if numbers == other_numbers and words and other_words and (words <= other_words or other_words <= words):
            subset.append(i)
    if len(subset) == 1:
        return subset[0]
    close = [
        i for i, k in enumerate(keys)
        if _parts(k)[1] == numbers and difflib.SequenceMatcher(None, key, k).ratio() >= 0.85
    ]
    return close[0] if len(close) == 1 else None


def _scheme_names(scheme: Any) -> list[str]:
    return [
        str(item.get("assessment_type") or item.get("tool") or item.get("name") or "") if isinstance(item, dict) else ""
        for item in (scheme if isinstance(scheme, list) else [])
    ]


def _place(component: str, scheme: Any, cards: list[dict], taken: set) -> tuple[Optional[int], Optional[str]]:
    """(scheme_index, card name) of a table row: a card first, else a scheme
    row that makes no card (the TEE, a total)."""
    free = [c for c in cards if c["name"] not in taken]
    i = match_name(component, [c["name"] for c in free])
    if i is not None:
        return free[i]["scheme_index"], free[i]["name"]
    j = match_name(component, _scheme_names(scheme))
    return (j, None) if j is not None else (None, None)


def _codes(numbers: Iterable[int], co_codes: list[str]) -> list[str]:
    """CO numbers as the course policy writes its codes ("CO-1" or "CO1")."""
    by_number = {}
    for code in co_codes:
        n = _co_number(code)
        if n is not None:
            by_number.setdefault(n, code)
    return [by_number.get(n, f"CO{n}") for n in numbers]


def build_assessment_co_map(rows: Optional[list[dict]], scheme: Any, co_codes: list[str]) -> Optional[list[dict]]:
    """The stored map (course_policies.assessment_co_map) from the read table."""
    if not rows:
        return None
    cards, _ = build_assessment_components(scheme)
    taken: set = set()
    out = []
    for row in rows:
        scheme_index, card = _place(row["component"], scheme, cards, taken)
        if card:
            taken.add(card)
        out.append({
            "component": row["component"],
            "scheme_index": scheme_index,
            "card": card,
            "co_codes": _codes(row.get("co_numbers") or [], co_codes),
            "provenance": {"method": "table", "page": row.get("page")},
        })
    return out


def rematch(entries: Optional[list[dict]], scheme: Any) -> Optional[list[dict]]:
    """Matches each entry to the scheme as it is now (after an edit moved
    its rows); COs and provenance are kept."""
    if entries is None:
        return None
    cards, _ = build_assessment_components(scheme)
    taken: set = set()
    out = []
    for entry in entries:
        scheme_index, card = _place(entry.get("card") or entry.get("component") or "", scheme, cards, taken)
        if card is None and entry.get("card"):
            scheme_index, card = _place(entry.get("component") or "", scheme, cards, taken)
        if card:
            taken.add(card)
        out.append({**entry, "scheme_index": scheme_index, "card": card})
    return out


def entry_for_card(entries: Optional[list[dict]], card_name: Optional[str], scheme_index: Optional[int] = None) -> Optional[dict]:
    """The entry of the card called `card_name` (made from scheme row
    `scheme_index`), or None."""
    if not entries or not card_name:
        return None
    key = component_key(card_name)
    for entry in entries:
        if entry.get("card") and component_key(entry["card"]) == key:
            return entry
    same_row = [e for e in entries if scheme_index is not None and e.get("scheme_index") == scheme_index]
    if len(same_row) == 1 and not same_row[0].get("card"):
        return same_row[0]
    i = match_name(card_name, [e.get("card") or e.get("component") or "" for e in entries])
    return entries[i] if i is not None else None
