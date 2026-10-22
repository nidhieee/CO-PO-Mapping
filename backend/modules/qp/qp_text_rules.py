"""Deterministic rules applied to the LLM's question paper output (M3.2 / M3.3).

Pure functions on the PDF's text, no LLM and no database; `qp_service.process_qp`
runs `post_process` on every extracted set. Where the text is clear it wins:

  * find_items(text) — every numbered item, walking the paper's numbering:
    "Q1.)" / "Q4.) Let R be …" (a top-level question, with its stem), "a.)" /
    "a)" (a part), "i)" / "ii)" (a sub-part; a roman numeral is a sub-part
    when a part is open and it is not that part's next letter). Numbering
    starts at the first "Q<n>" line, so the instructions ("1. Read …") are
    never items. Each item: number "Q1(a)(i)", parent, text, and its tag
    line when it has one.
  * parse_tag_line(line) — "CO-1,BL-1,3[0.5]", "CO-2, BL-2,3 [1]": CO codes
    (CO-1 / CO 1 / CO1 -> "CO1"), Bloom's levels ([1, 3]) and marks (the
    number in [ ] at the end of the line).
  * parse_choice_rule(text, top_numbers) — "The first question is
    compulsory. Attempt any two questions from the remaining questions",
    "Attempt any 3 out of 5", "Answer any two of Q2–Q5": the compulsory
    top-level questions and one group {members, choose}. Numbers as words
    (two … ten) or digits. No rule found -> None (nothing is guessed).
  * post_process(questions, text) — merges the items into the LLM's list:
    a leaf the LLM missed is added (source_method "regex"); marks / COs that
    disagree with a clear tag line take the tag line's value (the LLM's go to
    `llm_original`, kept in provenance); a heading the LLM skipped is added
    with marks null, one it gave marks to is turned back into a heading; BL
    levels come from the tag lines; with a choice rule, compulsory / optional
    and the group label and k are set on every question.

When the text has no "Q<n>" numbering the LLM's list is returned as it is.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

ROMANS = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}

_TOP = re.compile(r"^\s*Q\.?\s*(\d+)\s*\.?\s*\)?\s*\.?\s*(.*)$", re.IGNORECASE)
_PART = re.compile(r"^\s*\(?([a-z]{1,4})\s*(?:\.\s*\)|\)|\.)\s*(.*)$")
_TAG_END = re.compile(r"\[\s*(\d+(?:\.\d+)?)\s*\]\s*$")
_CO = re.compile(r"C\s*O\s*[-‐-―]?\s*0*(\d+)", re.IGNORECASE)
_BL = re.compile(r"BL\s*[-‐-―]?\s*(\d(?:\s*,\s*\d)*)", re.IGNORECASE)


@dataclass
class Tag:
    marks: float
    co_codes: list = field(default_factory=list)
    bloom_levels: list = field(default_factory=list)


@dataclass
class Item:
    number: str
    parent: Optional[str]
    level: int
    text: str = ""
    tag: Optional[Tag] = None
    children: list = field(default_factory=list)


def parse_tag_line(line: str) -> Optional[Tag]:
    """The tag at the end of a line: '... CO-1,BL-1,3[0.5]' -> Tag(0.5, ['CO1'], [1, 3])."""
    end = _TAG_END.search(line or "")
    if not end:
        return None
    before = line[: end.start()]
    codes = list(dict.fromkeys(f"CO{int(n)}" for n in _CO.findall(before)))
    levels: list[int] = []
    for group in _BL.findall(before):
        for part in group.split(","):
            part = part.strip()
            if part.isdigit() and 1 <= int(part) <= 6 and int(part) not in levels:
                levels.append(int(part))
    return Tag(marks=float(end.group(1)), co_codes=codes, bloom_levels=sorted(levels))


def _tag_text(line: str) -> str:
    """The line without its trailing tag (CO / BL codes and [marks])."""
    end = _TAG_END.search(line)
    if not end:
        return line
    before = line[: end.start()]
    first = min([m.start() for m in _CO.finditer(before)] + [m.start() for m in _BL.finditer(before)] + [len(before)])
    return before[:first].rstrip(" ,;")


def _next_letter(letter: str) -> str:
    return chr(ord(letter) + 1) if len(letter) == 1 else ""


def find_items(text: str) -> list[Item]:
    items: list[Item] = []
    by_number: dict[str, Item] = {}
    top: Optional[int] = None
    part: Optional[str] = None
    current: Optional[Item] = None

    def open_item(number: str, parent: Optional[str], level: int, first_text: str) -> Item:
        item = Item(number=number, parent=parent, level=level)
        if number in by_number:      # numbered twice: keep the first, append to it
            item = by_number[number]
        else:
            items.append(item)
            by_number[number] = item
            if parent and parent in by_number:
                by_number[parent].children.append(number)
        _add_line(item, first_text)
        return item

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _TOP.match(line)
        if m and (top is None or int(m.group(1)) != top):
            top, part = int(m.group(1)), None
            current = open_item(f"Q{top}", None, 0, m.group(2))
            continue
        if top is None:
            continue   # the header and the instructions
        p = _PART.match(line)
        if p:
            token = p.group(1).lower()
            is_roman = token in ROMANS
            if part is not None and is_roman and token != _next_letter(part):
                current = open_item(f"Q{top}({part})({token})", f"Q{top}({part})", 2, p.group(2))
                continue
            if len(token) == 1 or (part is None and is_roman):
                part = token
                current = open_item(f"Q{top}({token})", f"Q{top}", 1, p.group(2))
                continue
        if current is not None:
            _add_line(current, line)
    return items


def _add_line(item: Item, line: str) -> None:
    line = (line or "").strip()
    if not line:
        return
    tag = parse_tag_line(line)
    if tag is not None and item.tag is None:
        item.tag = tag
        line = _tag_text(line)
    if line and len(item.text) < 400:
        item.text = (item.text + " " + line).strip()[:400]


# ── The choice rule ─────────────────────────────────────────────────────────

def _count(word: str) -> Optional[int]:
    word = (word or "").strip().lower()
    if word.isdigit():
        return int(word)
    return _WORDS.get(word)


def parse_choice_rule(text: str, top_numbers: list[int]) -> Optional[dict]:
    """{"compulsory": [1], "members": [2, 3, 4], "choose": 2, "rule": "…"} or None."""
    flat = re.sub(r"\s+", " ", text or "").lower()
    tops = sorted(set(top_numbers))
    compulsory: set[int] = set()
    if re.search(r"\b(?:the\s+)?(?:first|1st)\s+question\s+is\s+compulsory", flat):
        compulsory.add(1)
    for n in re.findall(r"\bq(?:uestion)?\.?\s*(?:no\.?\s*)?(\d+)\s+is\s+compulsory", flat):
        compulsory.add(int(n))
    m = re.search(
        r"\b(?:attempt|answer|solve)\s+any\s+(\w+)\s*(?:questions?)?\s*"
        r"(?:(?:from|of|out\s+of)\s+(?:the\s+)?"
        r"(?P<rest>remaining|q\.?\s*(?P<a>\d+)\s*(?:[-–—]|to)\s*q?\.?\s*(?P<b>\d+)|(?P<n>\w+)))?",
        flat,
    )
    if not m:
        return None
    choose = _count(m.group(1))
    if choose is None:
        return None
    rest = [n for n in tops if n not in compulsory]
    if m.group("a") and m.group("b"):
        members = list(range(int(m.group("a")), int(m.group("b")) + 1))
    elif m.group("rest") == "remaining":
        members = rest if compulsory else []
    elif m.group("n") and _count(m.group("n")) is not None:
        total = _count(m.group("n"))
        members = tops if total == len(tops) else rest if compulsory and total == len(rest) else []
    else:
        members = rest
    if not members or any(n not in tops for n in members) or not 1 <= choose < len(members):
        return None
    if not compulsory:
        compulsory = {n for n in tops if n not in members}
    return {"compulsory": sorted(compulsory), "members": members, "choose": choose,
            "rule": m.group(0).strip()}


def _range_label(members: list[int]) -> str:
    names = [f"Q{n}" for n in members]
    consecutive = members == list(range(members[0], members[0] + len(members)))
    return f"{names[0]}–{names[-1]}" if consecutive and len(names) > 1 else ", ".join(names)


# ── Merging with the LLM output ─────────────────────────────────────────────

def _key(number: str) -> str:
    from modules.marks.marks_normalizer import normalize_question_id

    return normalize_question_id(number) or (number or "").strip().lower()


def _co_numbers(codes) -> set:
    return {int(n) for code in codes or [] for n in _CO.findall(str(code))}


def _top_of(number: str) -> Optional[int]:
    m = re.match(r"\s*Q?\.?\s*(\d+)", number or "", re.IGNORECASE)
    return int(m.group(1)) if m else None


def post_process(questions: list[dict], text: str) -> tuple[list[dict], Optional[dict]]:
    """(questions, choice rule) — see the module docstring."""
    items = find_items(text)
    if not items:
        return [dict(q) for q in questions], None
    llm = {}
    extras = []
    for q in questions:
        k = _key(q.get("question_no", ""))
        if k in llm:
            extras.append(dict(q))
        else:
            llm[k] = dict(q)

    out: list[dict] = []
    for item in items:
        k = _key(item.number)
        q = llm.pop(k, None)
        heading = bool(item.children)
        if q is None:
            if item.tag is None and not heading:
                continue   # a numbered line that is neither a question with marks nor a heading
            q = {
                "question_no": item.number, "text": item.text, "marks": None if heading else item.tag.marks,
                "section": None, "is_compulsory": None, "choice_group": None,
                "co_ids": [] if heading else list(item.tag.co_codes), "source_method": "regex",
            }
        else:
            original = {}
            if heading and q.get("marks") is not None:
                original["marks"] = q.get("marks")
                q["marks"] = None
            if item.tag is not None and not heading:
                if q.get("marks") is None or abs(float(q["marks"]) - item.tag.marks) > 1e-9:
                    original["marks"] = q.get("marks")
                    q["marks"] = item.tag.marks
                if item.tag.co_codes and _co_numbers(q.get("co_ids")) != _co_numbers(item.tag.co_codes):
                    original["co_ids"] = list(q.get("co_ids") or [])
                if item.tag.co_codes:
                    q["co_ids"] = list(item.tag.co_codes)
            if heading and q.get("co_ids") and not item.tag:
                # COs the LLM copied onto a heading belong to its sub-parts
                original["co_ids"] = list(q["co_ids"])
                q["co_ids"] = []
            if original:
                q["llm_original"] = original
            q["question_no"] = item.number
        q["bloom_levels"] = list(item.tag.bloom_levels) if item.tag and not heading else list(q.get("bloom_levels") or [])
        out.append(q)
    # What the LLM returned that the numbering does not show: kept as it was
    out.extend(llm.values())
    out.extend(extras)

    tops = sorted({n for n in (_top_of(i.number) for i in items if i.level == 0) if n is not None})
    rule = parse_choice_rule(text, tops)
    if rule:
        label = f"Any {rule['choose']} of {_range_label(rule['members'])}"
        for q in out:
            top = _top_of(q.get("question_no", ""))
            if top in rule["members"]:
                q["is_compulsory"], q["choice_group"], q["choose_count"] = False, label, rule["choose"]
            elif top in rule["compulsory"]:
                q["is_compulsory"], q["choice_group"], q["choose_count"] = True, None, None
        rule = {**rule, "label": label}
    return out, rule
