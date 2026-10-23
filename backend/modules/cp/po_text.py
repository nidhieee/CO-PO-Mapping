"""The Program Outcomes of a course policy, read from its text by code
(M3.5, QF-4 step 1, NEW-07, DEC-114): the LLM "Program outcomes" call runs
only when this finds no clean list.

Pure functions, no database and no LLM. The forms read, one PO per item, the
item starting a line (after an optional list number):

    1. PO1: Engineering Knowledge: Apply knowledge …        (DM)
    1. PO-1 An ability to apply knowledge of mathematics …  (SQA, no colon)
    2.2.1 PO-1: …        PO 1 - …        PO1. …

  * read_pos(raw_text) -> [{"id": "PO1", "description": …}] in number order,
    or [] when the codes found are not a clean run PO1..POn (no gap, no
    repeat, n >= MIN_POS). The description is the text up to the next PO
    item or the end of the list (a numbered heading, a mapping / legend /
    PSO / CO line), joined across line breaks and trimmed; a title such as
    "Engineering Knowledge:" stays part of it. Page headers and footers
    (a line repeated on several pages) and bare page numbers inside it are
    dropped.
  * PSOs are not read here (M3.5 leaves them as they were: the existing
    PSO detection in prompts/po_prompt.py).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional

MIN_POS = 6
_MAX_LINES = 14

# A PO item: optional list number ("1.", "2.2.1"), the code, then a separator and text on the same line
_ITEM = re.compile(
    r"^[ \t]*(?:\d+(?:\.\d+)*\.?[ \t]*|[a-z]\)[ \t]*)?PO[ \t]*[-–]?[ \t]*(\d{1,2})"
    r"(?:[ \t]*[:.\-–)][ \t]*|[ \t]+)(?=\S)",
    re.MULTILINE,
)
_CODES_ONLY = re.compile(r"^(?:\s*P?S?O\s*-?\s*\d{1,2}\b[\s,]*)+$", re.IGNORECASE)
# Lines that end a PO list (checked on lines after the item's first)
_HEADING = re.compile(r"^\s*(?:\d+(?:\.\d+)+\.?|\d+\.|[a-z]\.|[ivx]+\.)\s+[A-Z]")
_STOP = re.compile(
    r"mapping|^\s*(?:\d+(?:\.\d+)*\.?\s*)?(?:PSO|SO|CO)\s*-?\s*\d|program\s+specific|course\s+outcome|"
    r"^\s*[LMH]\s*[-:–]\s*(?:low|medium|high)|semester\b",
    re.IGNORECASE,
)
_PAGE_NUMBER = re.compile(r"^\s*(?:page\s*)?\d{1,3}\s*$", re.IGNORECASE)


def _repeated_lines(raw_text: str) -> set[str]:
    """Lines printed on several pages (headers, footers)."""
    counts = Counter(line.strip() for line in raw_text.splitlines() if len(line.strip()) >= 6)
    return {line for line, n in counts.items() if n >= 3}


def _description(raw_text: str, start: int, end: int, repeated: set[str]) -> str:
    """The item's text from `start` (after its code) to `end` (the next PO
    item), cut at the end of the list, without page headers and numbers."""
    lines = raw_text[start:end].splitlines()
    kept: list[str] = []
    for i, line in enumerate(lines):
        text = line.strip()
        if i > 0 and text and (text in repeated or _PAGE_NUMBER.match(text)):
            continue
        if i > 0 and text and (_HEADING.match(line) or _STOP.search(text)):
            break
        if i >= _MAX_LINES:
            break
        if text:
            kept.append(text)
    return re.sub(r"\s+", " ", " ".join(kept)).strip()


def find_pos(raw_text: str) -> list[dict]:
    """Every PO item found, in document order (may have gaps or repeats)."""
    text = raw_text or ""
    repeated = _repeated_lines(text)
    matches = [m for m in _ITEM.finditer(text)
               if not _CODES_ONLY.match(text[m.start():text.find("\n", m.start()) if "\n" in text[m.start():] else len(text)])]
    items = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        description = _description(text, m.end(), end, repeated)
        if description:
            items.append({"id": f"PO{int(m.group(1))}", "description": description, "offset": m.start()})
    return items


def read_pos(raw_text: str) -> list[dict]:
    """The POs when they form a clean run PO1..POn (n >= MIN_POS), else []
    (the caller then asks the LLM). A gap (PO7 then PO9) is not clean; a
    later repeat of the list (PO1 again, an annexure) ends it."""
    run: list[dict] = []
    for item in find_pos(raw_text):
        number = int(item["id"][2:])
        if number == len(run) + 1:
            run.append(item)
        elif number == 1:
            if len(run) >= MIN_POS:
                break                        # the list again, later in the document
            run = [item]                     # an earlier stray match was not the list
        elif number > len(run) + 1 and run:
            return []                        # a gap inside the list
        elif run and len(run) >= MIN_POS:
            break                            # a PO mentioned again after the list
    if len(run) < MIN_POS:
        return []
    return [{"id": i["id"], "description": i["description"]} for i in run]


def po_source_text(item: dict) -> Optional[str]:
    """What provenance quotes for a PO read here."""
    return f"{item.get('id') or ''}: {item.get('description') or ''}".strip(": ") or None
