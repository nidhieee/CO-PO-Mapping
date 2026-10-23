"""Set A / B question papers (M2.5, D-8 answered (b), DEC-110).

Pure functions, no database and no LLM:

  * detect_label(text, filename) — the set a paper is: a set marker in the
    text ("Set A", "SET-B", "Set: A", "Paper Set A", "Question Paper Set B",
    "Set No. C") on a short line of its own; else the file name's suffix
    ("CT1_A.pdf", "MT-B.pdf", "paper SetA.pdf", "qp_set_b.pdf"). None when
    neither says.
  * split_sets(text) — one PDF holding several sets: the text cut at each
    marker line; a marker repeated on the next page of the same set does not
    start a new set; the text before the first marker (the header) goes with
    the first set. Fewer than two different labels -> one piece.
  * compare_sets(primary, other) — the other set against the primary
    (question numbers matched by normalize_question_id): structure
    differences (errors: a question in one set only, different marks,
    different optional groups) and CO tag differences (notes: each student
    is scored with their own set's COs, M2.5b / DEC-112).
  * next_free_label(used) — the next letter not used yet (B, C …).

Only A–H count as set letters, and a marker must be on a line of its own
(at most a few words after it), so "Let Set A = {1, 2}" in a discrete
mathematics question is not a marker.
"""

import re
from decimal import Decimal
from pathlib import PurePath
from typing import Iterable, Optional

from modules.marks.marks_normalizer import normalize_question_id

SET_LETTERS = "ABCDEFGH"

# "Set A", "SET-B", "Set: A", "Set No. C", "Paper Set A", "Question Paper Set - B", "(Set A)"
_MARKER = re.compile(
    r"^[\s(\[]*(?i:(?:question\s+)?(?:paper\s+)?set)\s*(?i:no\.?)?\s*[-:–—.]?\s*\(?([A-H])\)?"
    r"(?P<rest>[^\n]*)$",
    re.MULTILINE,
)
# What may follow a marker on its line: nothing, punctuation, or a few short words
_REST_OK = re.compile(r"^[\s)\].:,;|–—-]*(?:[A-Za-z0-9()./ -]{0,30})$")
_FILENAME = re.compile(r"(?:^|[\s_\-.])(?i:set)?[\s_\-]?([A-Ha-h])$|(?i:set)[\s_\-]?([A-Ha-h])$")


def _markers(text: str) -> list[tuple[int, str]]:
    """(offset, letter) of each marker line in `text`."""
    out = []
    for match in _MARKER.finditer(text or ""):
        rest = match.group("rest")
        if "=" in rest or "{" in rest or not _REST_OK.match(rest):
            continue
        out.append((match.start(), match.group(1).upper()))
    return out


def label_from_filename(filename: Optional[str]) -> Optional[str]:
    stem = PurePath(filename or "").stem.strip()
    match = _FILENAME.search(stem)
    if not match:
        return None
    return (match.group(1) or match.group(2)).upper()


def detect_label(text: Optional[str], filename: Optional[str] = None) -> Optional[str]:
    """The set letter from the text's first marker, else from the file name."""
    markers = _markers(text or "")
    if markers:
        return markers[0][1]
    return label_from_filename(filename)


def split_sets(text: str) -> list[tuple[Optional[str], str]]:
    """[(label, text)] — one piece per set when the text holds two or more
    different set labels, else [(label or None, text)]."""
    markers = _markers(text or "")
    if len({letter for _, letter in markers}) < 2:
        return [(markers[0][1] if markers else None, text)]
    pieces: list[list] = []
    for offset, letter in markers:
        if pieces and pieces[-1][0] == letter:
            continue  # the same set's marker again (a page header)
        pieces.append([letter, offset])
    out = []
    for i, (letter, offset) in enumerate(pieces):
        start = 0 if i == 0 else offset
        end = pieces[i + 1][1] if i + 1 < len(pieces) else len(text)
        out.append((letter, text[start:end]))
    return out


def set_labels(qp_sets: Optional[list]) -> list[str]:
    """The labels, the primary first; [] for one paper."""
    sets = [s for s in qp_sets or [] if isinstance(s, dict) and s.get("label")]
    if len(sets) < 2:
        return []
    primary = next((s["label"] for s in sets if s.get("primary")), sets[0]["label"])
    return [primary] + [s["label"] for s in sets if s["label"] != primary]


def sets_note(qp_sets: Optional[list]) -> Optional[str]:
    """"Sets: A, B — …" when the paper has more than one set (the template's
    row 6, the report's Course Details). Each student is scored with their
    own set's COs (M2.5b, DEC-112)."""
    labels = set_labels(qp_sets)
    if not labels:
        return None
    return (f"Sets: {', '.join(labels)} (same structure). Write each student's set in the Set column; "
            f"each student is scored with their own set's COs.")


def next_free_label(used: Iterable[str]) -> str:
    taken = {u.upper() for u in used if u}
    for letter in SET_LETTERS:
        if letter not in taken:
            return letter
    n = 2
    while f"S{n}" in taken:
        n += 1
    return f"S{n}"


# ── Comparing two sets ──────────────────────────────────────────────────────

def _key(question_no: str) -> str:
    return normalize_question_id(question_no) or (question_no or "").strip().lower()


def _co_numbers(codes: Iterable[str]) -> set[int]:
    out = set()
    for code in codes or []:
        match = re.search(r"(\d+)\s*$", str(code))
        if match:
            out.add(int(match.group(1)))
    return out


def _marks_text(value) -> str:
    d = Decimal(str(value))
    return str(d.quantize(Decimal(1))) if d == d.to_integral_value() else format(d.normalize(), "f")


def leaves_of(questions: list[dict]) -> list[dict]:
    """The scorable items of an extracted set: those with marks that are
    not the parent of another item (Q1 when Q1(a) is there)."""
    keys = [_key(q.get("question_no", "")) for q in questions]
    out = []
    for q, key in zip(questions, keys):
        if q.get("marks") is None:
            continue
        if any(other != key and other.startswith(key + "(") for other in keys):
            continue
        out.append(q)
    return out


def _top(key: str) -> str:
    return key.split("(")[0]


def compare_sets(primary: dict, other: dict) -> dict:
    """`primary`: {"label", "questions": [{question_no, marks, co_codes}]
    (the scorable questions), "groups": [{"members": [top-level number],
    "choose_count"}]}; `other`: {"label", "questions": [{question_no, marks,
    co_codes, choice_group}]} as extracted. Returns {"errors": [str],
    "notes": [str], "rows": [...]} — the rows for the Compare panel. A CO
    difference is a note, not a problem (M2.5b)."""
    a, b = primary["label"], other["label"]
    a_rows = {_key(q["question_no"]): q for q in primary["questions"]}
    b_rows = {_key(q["question_no"]): q for q in leaves_of(other.get("questions") or [])}
    errors: list[str] = []
    notes: list[str] = []
    rows = []
    order = list(a_rows) + [k for k in b_rows if k not in a_rows]
    for key in order:
        qa, qb = a_rows.get(key), b_rows.get(key)
        row = {
            "question_no": (qa or qb)["question_no"],
            "cells": {
                a: {"marks": qa.get("marks"), "co_codes": list(qa.get("co_codes") or [])} if qa else None,
                b: {"marks": qb.get("marks"), "co_codes": list(qb.get("co_codes") or [])} if qb else None,
            },
            "structure_mismatch": False, "co_mismatch": False,
        }
        if qa is None:
            errors.append(f"Set {b}: {qb['question_no']} is not in Set {a}.")
            row["structure_mismatch"] = True
        elif qb is None:
            errors.append(f"Set {b}: {qa['question_no']} is missing (Set {a} has it).")
            row["structure_mismatch"] = True
        else:
            if Decimal(str(qa["marks"])) != Decimal(str(qb["marks"])):
                errors.append(
                    f"Set {b}: {qa['question_no']} is {_marks_text(qb['marks'])} marks, "
                    f"Set {a} has {_marks_text(qa['marks'])}."
                )
                row["structure_mismatch"] = True
            ca, cb = _co_numbers(qa.get("co_codes")), _co_numbers(qb.get("co_codes"))
            if cb and ca != cb:
                notes.append(
                    f"Set {b} tags {qa['question_no']} {', '.join(qb.get('co_codes') or [])} "
                    f"(Set {a}: {', '.join(qa.get('co_codes') or []) or 'no CO'}). "
                    f"Each student is scored with their own set's COs."
                )
                row["co_mismatch"] = True
        rows.append(row)

    # Optional groups: the primary's groups against the other set's choice-group pattern
    choice: dict[str, set] = {}
    for q in other.get("questions") or []:
        label = (q.get("choice_group") or "").strip().lower()
        if label and not q.get("is_compulsory"):
            choice.setdefault(label, set()).add(_top(_key(q.get("question_no", ""))))
    b_groups = {frozenset(members) for members in choice.values() if len(members) >= 2}
    a_groups = {frozenset(_top(_key(m)) for m in g["members"]) for g in primary.get("groups") or []}
    if b_groups and a_groups != b_groups:
        def text(groups):
            return "; ".join(sorted(", ".join(f"Q{m}" for m in sorted(g, key=lambda x: (len(x), x))) for g in groups)) or "none"
        errors.append(
            f"Set {b}: the optional questions are {text(b_groups)}; Set {a} has {text(a_groups)}."
        )
    return {"errors": errors, "notes": notes, "rows": rows}
