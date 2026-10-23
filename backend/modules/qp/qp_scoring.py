"""Scoring a question paper extraction against an expected file (M3.1).

Pure functions, shared by scripts/bench_qp.py and tests/test_m31_qp_baseline.py.

`expected` (backend/tests/fixtures/qp/<paper>.expected.json):
    {paper, total_marks, questions: [{question_no as printed "Q1(a)(i)",
     parent ("Q1(a)" or null), marks (null for a heading), co_codes ["CO1"],
     bloom_level (int or null), compulsory}], groups: [{members, choose}],
     baseline_score, needs_check}

`output` (what the pipeline produced, after the save-time structuring):
    {questions: [{question_no, parent, marks, co_codes, bloom_level,
     compulsory, choice_group}], groups: [{members, choose}],
     raw_questions: [the pipeline's items (LLM + post-pass), before structuring]}

Questions are matched by their normalized number ("Q1(a)(i)" = "1(a)(i)" =
"Q.1 a i"). Each category counts items right out of items expected; the
overall score is all of them together.

  leaves       expected leaves (marks not null) found as leaves     (P0-3)
  parents      expected headings in the pipeline's list (the LLM's   (P0-1)
               plus the post-pass's), before the save path derives any
  parent_links found leaves under the right parent                  (P0-1)
  numbering    found leaves whose number is written "Q1(a)(i)"      (P0-4)
  marks        found leaves with the right marks
  co_tags      found leaves with exactly the right CO set           (P0-2)
  compulsory   found leaves with the right compulsory flag
  bloom        found leaves with the right Bloom's level            (P0-6)
               (the HIGHEST of the output's bloom_levels vs the expected
               bloom_level; "bloom levels exact" — the whole list against the
               expected bloom_levels — is reported as information, not scored)
  groups       expected optional groups found with the same members (P0-5)
  choose       expected groups found with the right k               (P0-5)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from modules.marks.marks_normalizer import normalize_question_id

CATEGORIES = (
    "leaves", "parents", "parent_links", "numbering", "marks", "co_tags", "compulsory", "bloom", "groups", "choose",
)
_PRINTED_FORM = re.compile(r"^Q\d+(?:\([a-z]+\))*$")
_CO = re.compile(r"(\d+)\s*$")


def key(question_no: Optional[str]) -> str:
    return normalize_question_id(question_no) or (question_no or "").strip().lower()


def _co_set(codes) -> set:
    out = set()
    for code in codes or []:
        match = _CO.search(str(code))
        if match:
            out.add(int(match.group(1)))
    return out


def _marks_equal(a, b) -> bool:
    try:
        return a is not None and b is not None and abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return False


@dataclass
class Category:
    right: int = 0
    total: int = 0
    wrong: list = field(default_factory=list)   # what was missing / wrong, by question number

    @property
    def ok(self) -> bool:
        return self.right == self.total


@dataclass
class Score:
    categories: dict = field(default_factory=dict)
    missing: list = field(default_factory=list)
    extra: list = field(default_factory=list)
    # Information only (not in the score): whole BL lists right
    bloom_lists: Category = field(default_factory=Category)

    @property
    def right(self) -> int:
        return sum(c.right for c in self.categories.values())

    @property
    def total(self) -> int:
        return sum(c.total for c in self.categories.values())

    @property
    def percent(self) -> float:
        return 100.0 * self.right / self.total if self.total else 0.0

    def line(self, name: str) -> str:
        c = self.categories[name]
        return f"{c.right} of {c.total}"


def _check(category: Category, ok: bool, label: str) -> None:
    category.total += 1
    if ok:
        category.right += 1
    else:
        category.wrong.append(label)


def score(output: dict, expected: dict) -> Score:
    result = Score(categories={name: Category() for name in CATEGORIES})
    c = result.categories
    exp_questions = expected.get("questions") or []
    exp_leaves = [q for q in exp_questions if q.get("marks") is not None]
    exp_heads = [q for q in exp_questions if q.get("marks") is None]

    out_questions = output.get("questions") or []
    out_parent_keys = {key(q.get("parent")) for q in out_questions if q.get("parent")}
    out_leaves = {
        key(q["question_no"]): q for q in out_questions
        if q.get("marks") is not None and key(q["question_no"]) not in out_parent_keys
    }
    raw_keys = {key(q.get("question_no")) for q in output.get("raw_questions") or []}

    for exp in exp_leaves:
        k, label = key(exp["question_no"]), exp["question_no"]
        got = out_leaves.get(k)
        _check(c["leaves"], got is not None, label)
        if got is None:
            result.missing.append(label)
            continue
        _check(c["parent_links"], key(got.get("parent")) == key(exp.get("parent")) if exp.get("parent")
               else not got.get("parent"), label)
        _check(c["numbering"], bool(_PRINTED_FORM.match((got.get("question_no") or "").replace(" ", ""))), label)
        _check(c["marks"], _marks_equal(got.get("marks"), exp.get("marks")), label)
        _check(c["co_tags"], _co_set(got.get("co_codes")) == _co_set(exp.get("co_codes")), label)
        _check(c["compulsory"], bool(got.get("compulsory")) == bool(exp.get("compulsory")), label)
        levels = got.get("bloom_levels")
        highest = max(levels) if levels else got.get("bloom_level")
        _check(c["bloom"], highest == exp.get("bloom_level"), label)
        if "bloom_levels" in exp:
            _check(result.bloom_lists, sorted(levels or []) == sorted(exp.get("bloom_levels") or []), label)
    expected_keys = {key(q["question_no"]) for q in exp_leaves}
    result.extra = sorted(q["question_no"] for k, q in out_leaves.items() if k not in expected_keys)

    # Headings the LLM itself returned (the save path re-creates missing ones)
    for exp in exp_heads:
        _check(c["parents"], key(exp["question_no"]) in raw_keys, exp["question_no"])

    out_groups = [
        (frozenset(key(m) for m in g.get("members") or []), g.get("choose")) for g in output.get("groups") or []
    ]
    for exp in expected.get("groups") or []:
        members = frozenset(key(m) for m in exp.get("members") or [])
        label = ", ".join(exp.get("members") or [])
        found = [k for m, k in out_groups if m == members]
        _check(c["groups"], bool(found), label)
        _check(c["choose"], bool(found) and found[0] == exp.get("choose"), label)
    return result


def markdown(result: Score) -> list[str]:
    lines = ["| Category | Right | Wrong / missing |", "|---|---|---|"]
    for name in CATEGORIES:
        cat = result.categories[name]
        wrong = ", ".join(cat.wrong[:12]) + (" …" if len(cat.wrong) > 12 else "")
        lines.append(f"| {name} | {cat.right} of {cat.total} | {wrong or '—'} |")
    lines.append(f"| **overall** | **{result.right} of {result.total} ({result.percent:.1f}%)** | |")
    if result.bloom_lists.total:
        wrong = ", ".join(result.bloom_lists.wrong[:12])
        lines.append(f"| bloom levels exact (info) | {result.bloom_lists.right} of {result.bloom_lists.total} | {wrong or '—'} |")
    if result.missing:
        lines.append("")
        lines.append(f"Missing leaves: {', '.join(result.missing)}")
    if result.extra:
        lines.append(f"Extra leaves: {', '.join(result.extra)}")
    return lines
