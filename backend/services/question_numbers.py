"""Question numbers: their levels, their natural order and the label of an
optional group (NEW-11, NEW-13). Pure functions, no database access, so
review_validation, question_service and the marks template can all use
them without importing each other.

  * question_path("Q1(a)(i)") -> ["1", "(a)", "(i)"]
  * question_sort_key: number, then letter, then roman numeral —
    Q1 < Q1(a) < Q1(a)(i) < Q1(a)(ii) < Q1(b)(i) < Q2(a) < Q10. A parent
    sorts just before its first sub-part; a number that does not read as a
    question number sorts after every one that does.
  * sort_questions: rows (anything with question_no) in that order — how
    every list of questions is READ (NEW-19, DEC-106); the stored
    display_order only breaks ties between numbers that read the same.
  * group_label(["Q2", "Q3", "Q4"]) -> "Q2–Q4"; ["Q2", "Q4"] -> "Q2, Q4".
  * outcome_sort_key: CO / PO / PSO codes by number — PO1 < PO2 < … < PO10
    (NEW-17), "PO-1" = "PO1".
"""

import re
from typing import Iterable, Optional

from modules.marks.marks_normalizer import normalize_question_id

_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
_ROMAN_RE = re.compile(r"^[ivxlc]+$")


def question_path(question_no: str) -> Optional[list[str]]:
    """A question number split into its levels: "Q1(a)(i)" -> ["1", "(a)",
    "(i)"]; "Q2" -> ["2"]. None when it does not read as a question number."""
    norm = normalize_question_id(question_no)
    if not norm:
        return None
    match = re.fullmatch(r"(\d+)((?:\([^()]+\))*)", norm)
    if not match:
        return None
    return [match.group(1), *re.findall(r"\([^()]+\)", match.group(2))]


def _roman_value(text: str) -> int:
    total = 0
    for i, ch in enumerate(text):
        value = _ROMAN[ch]
        total += -value if i + 1 < len(text) and _ROMAN[text[i + 1]] > value else value
    return total


def _level_key(level: int, part: str) -> tuple:
    """One level of a number: the question number (level 0), a letter
    (level 1), a roman numeral (level 2 and below)."""
    text = part.strip("()").strip().lower()
    if text.isdigit():
        return (0, int(text), "")
    if level >= 2 and _ROMAN_RE.match(text):
        return (0, _roman_value(text), "")
    if len(text) == 1 and text.isalpha():
        return (0, ord(text) - ord("a") + 1, "")
    if _ROMAN_RE.match(text):
        return (0, _roman_value(text), "")
    return (1, 0, text)


def question_sort_key(question_no: str) -> tuple:
    """The natural order of question numbers (NEW-13)."""
    path = question_path(question_no or "")
    if not path:
        return (1, ())
    return (0, tuple(_level_key(level, part) for level, part in enumerate(path)))


def question_order_key(question) -> tuple:
    """A question row's place: its number first (NEW-19), then the stored
    display_order and question_no for numbers that do not read as one."""
    order = getattr(question, "display_order", None)
    return (
        question_sort_key(question.question_no), order is None, order or 0, question.question_no or "",
    )


def sort_questions(questions: Iterable) -> list:
    """Question rows in question-number order, parents before their sub-parts."""
    return sorted(questions, key=question_order_key)


def _display(question_no: str) -> str:
    path = question_path(question_no or "")
    return "Q" + "".join(path) if path else (question_no or "").strip()


def group_label(question_nos: Iterable[str]) -> str:
    """An optional group's label, from its members in number order:
    consecutive top-level questions -> "Q2–Q4", otherwise "Q2, Q4" (NEW-11)."""
    nos = sorted(question_nos, key=question_sort_key)
    if not nos:
        return ""
    names = [_display(no) for no in nos]
    paths = [question_path(no) for no in nos]
    if len(nos) > 1 and all(p and len(p) == 1 for p in paths):
        numbers = [int(p[0]) for p in paths]
        if numbers == list(range(numbers[0], numbers[0] + len(numbers))):
            return f"{names[0]}–{names[-1]}"
    return ", ".join(names)


_OUTCOME_CODE = re.compile(r"^\s*([A-Za-z]+)[\s\-‐-―]*0*(\d+)\s*$")


def outcome_sort_key(code: Optional[str]) -> tuple:
    """Natural order of outcome codes by their number (NEW-17): PO1 < PO2 <
    … < PO10 < PO12, PSO1 < PSO2, CO-1 = CO1. A code that is not letters +
    number sorts after the well-formed ones of the same kind."""
    text = (code or "").strip()
    match = _OUTCOME_CODE.match(text)
    if match:
        return (match.group(1).upper(), 0, int(match.group(2)), text)
    return (re.sub(r"[^A-Za-z].*$", "", text).upper(), 1, 0, text)
