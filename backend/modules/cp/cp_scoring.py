"""Scoring a course policy extraction against an expected file (M3.4).

Pure functions, shared by scripts/bench_cp.py and tests/test_m34_cp_baseline.py
(the QP pattern of modules/qp/qp_scoring.py).

`expected` (backend/tests/fixtures/cp/<name>.expected.json):
    {name, course: {name, code}, cos: [{code, text_starts}], pos: [codes],
     psos: [codes], mapping: [{co, po, strength}] (po may be a PSO),
     scheme: [{name, type, marks, group, makes_card}], co_map: [{component,
     co_codes}] (optional), legend (as printed, not scored),
     baseline_score, needs_check}

`output`: process_cp's parsed_data (metadata, course_outcomes,
program_outcomes, program_specific_outcomes, co_po_mapping,
assessment_scheme, assessment_co_table), read with the same rules the app
uses (a scheme row's type, marks and whether it makes a card come from
modules/cp/assessment_scheme.py, as the review shows them).

Codes are compared by kind and number ("CO-1" = "CO1", "PO-10" = "PO10");
scheme rows and co_map components are matched by name like the app does
(assessment_co_map.match_name: "Tutorials" = "Tutorial", "Presentation" =
"Presentation based on Application"). Each category counts items right out
of items checked; an extra item (a PO, a mapping cell or a scheme row the
expected file does not have) counts as one wrong item. Overall = all
categories together.

  course    course name and code
  cos       each expected CO found, its text starting as expected
  pos       each expected PO found (+ extras)
  psos      each expected PSO found (+ extras)
  mapping   each expected cell with the right strength (+ extra cells)
  scheme    each expected row found with the right marks, type (rows that
            make a card), group and card / no card (+ extra rows)  (P0-7)
  co_map    each expected component with the right COs
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional

from modules.cp.assessment_co_map import match_name
from modules.cp.assessment_scheme import (
    _parse_marks, build_assessment_components, is_aggregate, is_term_end, map_assessment_type,
)

CATEGORIES = ("course", "cos", "pos", "psos", "mapping", "scheme", "co_map")
_CODE = re.compile(r"^\s*([A-Za-z]+)\s*[-‐–_.:]?\s*0*(\d+)\s*$")


def code_key(code: Any) -> str:
    """"CO-1" -> "CO1", "pso 2" -> "PSO2"; anything else upper-cased as is."""
    match = _CODE.match(str(code or ""))
    return f"{match.group(1).upper()}{int(match.group(2))}" if match else str(code or "").strip().upper()


def _norm(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _number(value: Any) -> Optional[Decimal]:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except Exception:
        return None


@dataclass
class Category:
    right: int = 0
    total: int = 0
    wrong: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.right == self.total


@dataclass
class Score:
    categories: dict = field(default_factory=dict)

    @property
    def right(self) -> int:
        return sum(c.right for c in self.categories.values())

    @property
    def total(self) -> int:
        return sum(c.total for c in self.categories.values())

    @property
    def percent(self) -> float:
        return 100.0 * self.right / self.total if self.total else 0.0


def _check(category: Category, ok: bool, label: str) -> None:
    category.total += 1
    if ok:
        category.right += 1
    else:
        category.wrong.append(label)


def scheme_view(scheme: Any) -> list[dict]:
    """Each stored scheme row as the review reads it: {name, type, marks
    (scaled when scaled, else raw), group, makes_card}."""
    out = []
    for item in scheme if isinstance(scheme, list) else []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("assessment_type") or "").strip()
        components, _ = build_assessment_components([item])
        raw, scaled = _parse_marks(str(item.get("weightage") or ""), str(item.get("rules") or ""))
        if components:
            kind = components[0]["type"]
        else:
            kind = item.get("type") or map_assessment_type(name)[0]
            if is_term_end(name, kind):
                kind = "Final Exam"
            elif is_aggregate(name):
                kind = None
        out.append({
            "name": name, "type": kind, "marks": scaled if scaled is not None else raw,
            "group": (item.get("group") or None), "makes_card": bool(components),
        })
    return out


def _codes(items: Any) -> list[str]:
    return [code_key(i.get("id")) for i in items or [] if isinstance(i, dict) and str(i.get("id") or "").strip()]


def score(output: dict, expected: dict) -> Score:
    result = Score(categories={name: Category() for name in CATEGORIES})
    c = result.categories

    # Course name and code
    meta = output.get("metadata") or {}
    exp_course = expected.get("course") or {}
    got_name = _norm(meta.get("course_name"))
    want_name = _norm(exp_course.get("name"))
    _check(c["course"], bool(want_name) and (got_name == want_name or _norm(re.sub(r"\([^)]*\)", "", str(
        meta.get("course_name") or ""))) == want_name), "name")
    _check(c["course"], code_key(meta.get("course_code")).replace(" ", "") == code_key(exp_course.get("code")).replace(" ", ""),
           "code")

    # COs
    got_cos = {code_key(co.get("id")): _norm(co.get("description")) for co in output.get("course_outcomes") or []}
    for co in expected.get("cos") or []:
        key = code_key(co["code"])
        text = got_cos.get(key)
        _check(c["cos"], text is not None and text.startswith(_norm(co.get("text_starts"))), co["code"])
    for key in sorted(set(got_cos) - {code_key(co["code"]) for co in expected.get("cos") or []}):
        _check(c["cos"], False, f"extra {key}")

    # POs and PSOs
    for name, field_name in (("pos", "program_outcomes"), ("psos", "program_specific_outcomes")):
        got = set(_codes(output.get(field_name)))
        want = [code_key(x) for x in expected.get(name) or []]
        for key in want:
            _check(c[name], key in got, key)
        for key in sorted(got - set(want)):
            _check(c[name], False, f"extra {key}")

    # Mapping cells
    got_cells = {}
    for co, row in (output.get("co_po_mapping") or {}).items():
        for po, strength in (row or {}).items():
            if strength not in (None, 0, "0", ""):
                got_cells[(code_key(co), code_key(po))] = int(strength)
    want_cells = {(code_key(m["co"]), code_key(m["po"])): int(m["strength"]) for m in expected.get("mapping") or []}
    for (co, po), strength in want_cells.items():
        _check(c["mapping"], got_cells.get((co, po)) == strength, f"{co}-{po}")
    for co, po in sorted(set(got_cells) - set(want_cells)):
        _check(c["mapping"], False, f"extra {co}-{po}")

    # Scheme rows (P0-7: Tutorial and Class Participation stay apart, with their types and groups)
    got_rows = scheme_view(output.get("assessment_scheme"))
    names = [r["name"] for r in got_rows]
    taken: set = set()
    for row in expected.get("scheme") or []:
        i = match_name(row["name"], names)
        if i is None or i in taken:
            _check(c["scheme"], False, f"{row['name']} (missing)")
            continue
        taken.add(i)
        got = got_rows[i]
        problems = []
        if _number(got["marks"]) != _number(row.get("marks")):
            problems.append(f"marks {got['marks']}")
        if row.get("makes_card") and got["type"] != row.get("type"):
            problems.append(f"type {got['type']}")
        if _norm(got["group"]) != _norm(row.get("group")):
            problems.append(f"group {got['group'] or '—'}")
        if got["makes_card"] != bool(row.get("makes_card")):
            problems.append("card" if got["makes_card"] else "no card")
        _check(c["scheme"], not problems, f"{row['name']} ({', '.join(problems)})")
    for i, got in enumerate(got_rows):
        if i not in taken:
            _check(c["scheme"], False, f"extra {got['name']}")

    # The CO × assessment table (M2.4)
    got_map = [(r.get("component") or "", {int(n) for n in r.get("co_numbers") or []})
               for r in output.get("assessment_co_table") or []]
    for row in expected.get("co_map") or []:
        i = match_name(row["component"], [name for name, _ in got_map])
        want = {int(code_key(x)[2:]) for x in row.get("co_codes") or []}
        _check(c["co_map"], i is not None and got_map[i][1] == want, row["component"])
    return result


def markdown(result: Score) -> list[str]:
    lines = ["| Category | Right | Wrong / missing |", "|---|---|---|"]
    for name in CATEGORIES:
        cat = result.categories[name]
        if not cat.total:
            lines.append(f"| {name} | — | not in the expected file |")
            continue
        wrong = ", ".join(cat.wrong[:12]) + (" …" if len(cat.wrong) > 12 else "")
        lines.append(f"| {name} | {cat.right} of {cat.total} | {wrong or '—'} |")
    lines.append(f"| **overall** | **{result.right} of {result.total} ({result.percent:.1f}%)** | |")
    return lines
