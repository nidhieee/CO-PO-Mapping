"""Verify a class's attainment numbers end to end (M2.6, ATTAIN-VERIFY).

    cd backend
    python -m scripts.verify_attainment --class <class slug or id> [--course <course slug>] [--out report.md]

Read-only: the database session is a READ ONLY transaction and is rolled
back; the workbooks are built in memory and evaluated with pycel; nothing is
saved. Exit code 0 when every check agrees, 1 when any differs, 2 when the
class cannot be found. A check that could not run (pycel not installed, a
workbook that could not be built) is SKIPPED with its reason and is not a
difference (M2.6b); cards without a calculation (or from an old engine) are
listed with "press Generate on <card>", and the class workbook is then built
from the calculated cards only ("Workbook (partial: N of M cards)").

A deliberately separate "second opinion" — plain loops, nothing imported
from modules/attainment/engine.py — works the numbers out again from the
stored marks with the rules DEC-84 … DEC-107:

  * leaf questions only (a question with sub-parts is scored through them);
    a student attains a question with marks >= 40% of its max;
  * attempts per student and top-level question: any answered part -> the
    question is attempted and its blank parts count 0; a compulsory question
    left blank -> attempted with 0; an optional one (in a group) left blank
    -> not attempted; AB and no number anywhere -> absent, left out;
  * question % = passing / attempting x 100; a card's CO % = the average of
    the % of its questions tagged with that CO; a marks-only card is its one
    column, for the COs the card tests; with several sets (DEC-112) each
    (question, CO) counts only the students whose own set tags it, and the
    CO % averages those;
  * class CO % = weighted by the card's course policy scheme marks (else its
    max marks, else its paper's total); the TEE and ICA totals never count;
  * PO / PSO % = sum(strength x CO %) / sum(strength).

It is compared, with a tolerance of 0.01, against:

  * per card: the stored calculation (question_attainments, co_attainments)
    and the per-assessment report workbook (Attainment sheet, pycel);
  * per class: what the dashboard shows (class_attainment_service) and the
    class workbook (the ICA "Weighted average % Attainment" row and the PO /
    PSO table, pycel).

Plus: parent questions never carry marks or counts (B-06); no TEE card or
ICA total among the weights; every calculation is from the current engine
version (else "regenerate <card>"). Labels are question numbers, CO / PO
codes and assessment names only — never a student.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

TOLERANCE = 0.01
INSTALL_HINT = "run python -m pip install -r backend/requirements-dev.txt"
THRESHOLD = Decimal("0.40")
HUNDRED = Decimal(100)
_TEE = re.compile(
    r"\btee\b|\bese\b|term[\s-]*end|end[\s-]*(?:sem(?:ester)?|term)\b|semester[\s-]*end|final\s*(?:exam|examination)",
    re.IGNORECASE,
)
_ICA = re.compile(r"^\s*(?:ica\b|internal\s+continuous\s+assessment)", re.IGNORECASE)


def is_tee_or_ica(name: str, kind: Optional[str] = None) -> bool:
    return kind == "Final Exam" or bool(_TEE.search(name or "")) or bool(_ICA.match(name or ""))


# ══════════════════════════════════════════════════════════════════════════════
# The second opinion (plain, no engine import)
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class PlainQuestion:
    id: Any
    number: str
    max_marks: Decimal
    parent_id: Any = None
    group_id: Any = None
    co_codes: list = field(default_factory=list)


def numbers_of(questions: list[PlainQuestion]) -> dict:
    return {q.id: q.number for q in questions}


def _set_tags(assessment, scored: list[PlainQuestion]) -> Optional[dict]:
    """{label: {question id: [codes]}} from the card's qp_sets (the primary's
    from its questions' tags), or None for one set."""
    from modules.marks.marks_normalizer import normalize_question_id

    sets = [s for s in (assessment.qp_sets or []) if isinstance(s, dict) and s.get("label")]
    if len(sets) < 2:
        return None
    key = lambda no: normalize_question_id(no) or (no or "").strip().lower()  # noqa: E731
    by_key = {key(q.number): q.id for q in scored}
    out = {}
    for entry in sets:
        if entry.get("primary"):
            out[entry["label"]] = {q.id: list(q.co_codes) for q in scored}
        else:
            out[entry["label"]] = {
                by_key[key(item.get("question_no"))]: list(item.get("co_codes") or [])
                for item in entry.get("questions") or [] if key(item.get("question_no")) in by_key
            }
    return out


def leaves_of(questions: list[PlainQuestion]) -> list[PlainQuestion]:
    parents = {q.parent_id for q in questions if q.parent_id is not None}
    return [q for q in questions if q.id not in parents]


def top_level_of(question: PlainQuestion, by_id: dict) -> PlainQuestion:
    seen = set()
    while question.parent_id in by_id and question.id not in seen:
        seen.add(question.id)
        question = by_id[question.parent_id]
    return question


def second_opinion_questions(questions: list[PlainQuestion], scored: list[PlainQuestion], cells: dict) -> dict:
    """`cells`: {student: {question id: Decimal | "AB" | None}}. Returns
    {question id: (attempting, passing, % or None)} for the scored questions."""
    by_id = {q.id: q for q in questions}
    groups: dict = {}
    for q in scored:
        top = top_level_of(q, by_id)
        groups.setdefault(top.id, (top, []))[1].append(q)
    attempting = {q.id: 0 for q in scored}
    passing = {q.id: 0 for q in scored}
    for row in cells.values():
        values = [row.get(q.id) for q in scored]
        has_number = any(isinstance(v, Decimal) for v in values)
        has_ab = any(v == "AB" for v in values)
        if has_ab and not has_number:
            continue  # absent: left out of everything
        for top, members in groups.values():
            answered = any(isinstance(row.get(q.id), Decimal) for q in members)
            optional = top.group_id is not None
            if not answered and optional:
                continue  # an optional question left blank: not attempted
            for q in members:
                mark = row.get(q.id) if isinstance(row.get(q.id), Decimal) else Decimal(0)
                attempting[q.id] += 1
                if mark >= q.max_marks * THRESHOLD:
                    passing[q.id] += 1
    out = {}
    for q in scored:
        pct = Decimal(passing[q.id]) * HUNDRED / Decimal(attempting[q.id]) if attempting[q.id] else None
        out[q.id] = (attempting[q.id], passing[q.id], pct)
    return out


def second_opinion_set_cos(questions: list[PlainQuestion], scored: list[PlainQuestion], cells: dict,
                           student_set: dict, tags_by_set: dict) -> tuple[dict, dict]:
    """Several sets (DEC-112), worked out again: for question q and CO c,
    attempting / passing over the students whose own set tags q with c.
    `student_set`: {student: label}; `tags_by_set`: {label: {question id:
    [codes]}}. Returns ({(question id, code): (attempting, passing, %)},
    {code: card CO %})."""
    out: dict = {}
    for student, row in cells.items():
        tags = tags_by_set.get(student_set[student], {})
        one = second_opinion_questions(questions, scored, {student: row})
        for q in scored:
            attempted, passed, _ = one[q.id]
            for code in tags.get(q.id, []):
                a, p = out.get((q.id, code), (0, 0))
                out[(q.id, code)] = (a + attempted, p + passed)
    # Every (question, CO) some set tags, even when no student of that set attempted it
    for tags in tags_by_set.values():
        for qid, codes in tags.items():
            for code in codes:
                out.setdefault((qid, code), (0, 0))
    results = {k: (a, p, Decimal(p) * HUNDRED / Decimal(a) if a else None) for k, (a, p) in out.items()}
    per_co: dict = {}
    for (qid, code), (_, _, pct) in results.items():
        per_co.setdefault(code, [])
        if pct is not None:
            per_co[code].append(pct)
    return results, {code: sum(v) / Decimal(len(v)) for code, v in per_co.items() if v}


def second_opinion_cos(scored: list[PlainQuestion], results: dict) -> dict:
    """CO -> the average of the % of its questions that have one."""
    values: dict = {}
    for q in scored:
        pct = results[q.id][2]
        for code in q.co_codes:
            values.setdefault(code, [])
            if pct is not None:
                values[code].append(pct)
    return {code: sum(v) / Decimal(len(v)) for code, v in values.items() if v}


def second_opinion_class(cards: list[dict], co_codes: list[str], mappings: list[tuple]) -> tuple[dict, dict]:
    """`cards`: [{"name", "weight", "cos": {code: %}}] (TEE / ICA already out);
    `mappings`: [(co code, outcome code, strength)]. Returns (CO %, PO/PSO %)."""
    co_pct = {}
    for code in co_codes:
        num = den = Decimal(0)
        for card in cards:
            value = card["cos"].get(code)
            if value is None or not card["weight"]:
                continue
            num += Decimal(card["weight"]) * value
            den += Decimal(card["weight"])
        co_pct[code] = num / den if den else None
    outcome_num: dict = {}
    outcome_den: dict = {}
    for co, outcome, strength in mappings:
        outcome_num.setdefault(outcome, Decimal(0))
        outcome_den.setdefault(outcome, Decimal(0))
        if co_pct.get(co) is None or not strength:
            continue
        outcome_num[outcome] += Decimal(int(strength)) * co_pct[co]
        outcome_den[outcome] += Decimal(int(strength))
    outcome_pct = {o: (outcome_num[o] / outcome_den[o] if outcome_den[o] else None) for o in outcome_num}
    return co_pct, outcome_pct


# ══════════════════════════════════════════════════════════════════════════════
# Checks and output
# ══════════════════════════════════════════════════════════════════════════════

_MISSING = object()


def _num(value) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _fmt(value) -> str:
    if value is _MISSING:
        return "–"
    number = _num(value)
    if number is None:
        return "blank" if value in (None, "") else str(value)
    return f"{number:.2f}".rstrip("0").rstrip(".") if number != int(number) else str(int(number))


OK, DIFF, SKIPPED, TODO = "OK", "DIFF", "SKIPPED", "TO DO"


@dataclass
class Check:
    item: str
    second: Any = _MISSING
    stored: Any = _MISSING
    dashboard: Any = _MISSING
    workbook: Any = _MISSING
    note: str = ""
    status: str = OK

    @property
    def ok(self) -> bool:
        """Only a DIFF is a difference; SKIPPED and TO DO are not."""
        return self.status != DIFF


def agree(check: Check) -> Check:
    values = [v for v in (check.second, check.stored, check.dashboard, check.workbook) if v is not _MISSING]
    numbers = [_num(v) for v in values]
    if all(n is None for n in numbers):
        check.status = OK
    elif any(n is None for n in numbers):
        check.status = DIFF
    else:
        check.status = OK if max(numbers) - min(numbers) <= TOLERANCE else DIFF
    return check


def diff(item: str, note: str, **values) -> Check:
    return Check(item, note=note, status=DIFF, **values)


def skipped(item: str, reason: str) -> Check:
    return Check(item, note=reason, status=SKIPPED)


def pycel_missing() -> Optional[str]:
    """The reason the workbook checks cannot run, or None (M2.6b)."""
    if importlib.util.find_spec("pycel") is None:
        return f"pycel not installed: {INSTALL_HINT}"
    return None


def why(exc: BaseException) -> str:
    """The real reason a build could not run, for the report."""
    if isinstance(exc, ModuleNotFoundError):
        return f"{exc.name or 'a module'} not installed: {INSTALL_HINT}"
    message = getattr(exc, "message", None) or str(exc)
    first = (message.strip().splitlines() or [""])[0][:200]
    return f"{type(exc).__name__}: {first}" if first else type(exc).__name__


@dataclass
class Section:
    title: str
    checks: list[Check] = field(default_factory=list)
    workbook_label: str = "Workbook"

    def add(self, check: Check, compare: bool = True) -> Check:
        self.checks.append(agree(check) if compare else check)
        return check


@dataclass
class Result:
    class_name: str
    sections: list[Section] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(len(s.checks) for s in self.sections)

    @property
    def differences(self) -> int:
        return sum(1 for s in self.sections for c in s.checks if c.status == DIFF)

    @property
    def skipped(self) -> list[str]:
        """"<section>: <item> — <reason>" of each check that could not run."""
        return [f"{s.title}: {c.item} — {c.note}" for s in self.sections for c in s.checks if c.status == SKIPPED]

    def markdown(self) -> str:
        lines = [f"# Attainment verification — {self.class_name}", ""]
        for section in self.sections:
            lines += [f"## {section.title}", "",
                      f"| Item | Second opinion | Stored | Dashboard | {section.workbook_label} | Result |",
                      "|---|---|---|---|---|---|"]
            for c in section.checks:
                result = c.status + (f" — {c.note}" if c.note else "")
                lines.append(
                    f"| {c.item} | {_fmt(c.second)} | {_fmt(c.stored)} | {_fmt(c.dashboard)} | {_fmt(c.workbook)} | {result} |"
                )
            lines.append("")
        lines.append(f"**{self.total} checks, {self.differences} differences**")
        if self.skipped:
            lines.append("")
            lines.append(f"Skipped ({len(self.skipped)}): " + "; ".join(self.skipped))
        return "\n".join(lines) + "\n"


# ══════════════════════════════════════════════════════════════════════════════
# Reading the database (read-only) and the workbooks (in memory)
# ══════════════════════════════════════════════════════════════════════════════

def _reader():
    """Services check access; the script reads as an admin that writes nothing."""
    return SimpleNamespace(id=uuid.UUID(int=0), role="ADMIN", email=None, full_name="verify_attainment")


def _compiler(content: bytes):
    import openpyxl
    from pycel import ExcelCompiler

    return ExcelCompiler(excel=openpyxl.load_workbook(BytesIO(content)))


def _evaluate(compiler, sheet: str, coordinate: str):
    try:
        return compiler.evaluate(f"'{sheet}'!{coordinate}")
    except Exception as exc:  # a broken formula is a difference, not a crash
        return f"error: {type(exc).__name__}"


def _report_cells(content: bytes) -> tuple[dict, dict, Any]:
    """Per-assessment report: (question no -> % cell, CO code -> average cell, compiler)."""
    import openpyxl

    wb = openpyxl.load_workbook(BytesIO(content))
    sheet = wb["Attainment"]
    rows_b = {sheet.cell(r, 2).value: r for r in range(1, sheet.max_row + 1)}
    q_row, pct_row = rows_b.get("Question No."), rows_b.get("% Attainment")
    questions = {}
    if q_row and pct_row:
        for c in range(3, sheet.max_column + 1):
            label = sheet.cell(q_row, c).value
            if label:
                questions[str(label)] = sheet.cell(pct_row, c).coordinate
    cos = {}
    average_row = next((r for r in range(1, sheet.max_row + 1) if sheet.cell(r, 3).value == "Average % Attainment"), None)
    if average_row:
        for c in range(4, sheet.max_column + 1):
            code = sheet.cell(average_row - 1, c).value
            if code:
                cos[str(code)] = sheet.cell(average_row, c).coordinate
    return questions, cos, _compiler(content)


def _class_workbook_cells(content: bytes) -> tuple[dict, dict, list[str], Any]:
    """Class workbook: (CO -> weighted cell, PO/PSO -> cell, card names in the ICA table, compiler)."""
    import openpyxl

    wb = openpyxl.load_workbook(BytesIO(content))
    sheet = wb["CO Attainment Analysis"]
    rows = {}
    for r in range(1, sheet.max_row + 1):
        value = sheet.cell(r, 1).value
        if value is not None:
            rows.setdefault(str(value), r)
    cos, outcomes, cards = {}, {}, []
    ica = rows.get("ICA: all assessments")
    weighted = rows.get("Weighted average % Attainment")
    if ica and weighted:
        header = ica + 1
        for c in range(3, sheet.max_column + 1):
            code = sheet.cell(header, c).value
            if code:
                cos[str(code)] = sheet.cell(weighted, c).coordinate
        cards = [str(sheet.cell(r, 1).value) for r in range(header + 1, weighted) if sheet.cell(r, 1).value]
        for r in range(weighted + 1, sheet.max_row + 1):
            code = sheet.cell(r, 1).value
            if isinstance(code, str) and re.fullmatch(r"(?:PO|PSO)\s*-?\d+", code.strip(), re.IGNORECASE):
                outcomes[code] = sheet.cell(r, 2).coordinate
    return cos, outcomes, cards, _compiler(content)


def _plain_questions(db, assessment) -> tuple[list[PlainQuestion], list[PlainQuestion]]:
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from models import AssessmentCourseOutcome, CourseOutcome, Question, QuestionCOMapping
    from services import workflow
    from services.marks_template_service import MARKS_ONLY_FLAG

    rows = list(db.scalars(
        select(Question).where(Question.assessment_id == assessment.id)
        .options(selectinload(Question.co_mappings).selectinload(QuestionCOMapping.course_outcome))
    ))
    questions = [
        PlainQuestion(
            id=q.id, number=q.question_no, max_marks=Decimal(q.max_marks or 0), parent_id=q.parent_question_id,
            group_id=q.group_id,
            co_codes=sorted({m.course_outcome.code for m in q.co_mappings if m.course_outcome is not None}),
        )
        for q in rows
    ]
    if workflow.is_marks_only(assessment):
        # The card's one column, for the COs the card tests
        card_cos = sorted(db.scalars(
            select(CourseOutcome.code)
            .join(AssessmentCourseOutcome, AssessmentCourseOutcome.co_id == CourseOutcome.id)
            .where(AssessmentCourseOutcome.assessment_id == assessment.id)
        ))
        flagged = {q.id for q in rows if (q.raw_data or {}).get(MARKS_ONLY_FLAG)}
        scored = [q for q in questions if q.id in flagged]
        for q in scored:
            q.co_codes = card_cos
        return questions, scored
    legacy_totals = {q.id for q in rows if (q.raw_data or {}).get("is_parent_total")}
    return questions, [q for q in leaves_of(questions) if q.id not in legacy_totals]


def _cells(db, marks_upload_id) -> dict:
    from sqlalchemy import select

    from models import StudentMark

    cells: dict = {}
    for student_id, question_id, mark, absent in db.execute(
        select(StudentMark.student_id, StudentMark.question_id, StudentMark.marks, StudentMark.absent)
        .where(StudentMark.marks_upload_id == marks_upload_id)
    ):
        cells.setdefault(student_id, {})[question_id] = "AB" if absent else (Decimal(mark) if mark is not None else None)
    return cells


def _weight(policy, assessment, scored: list[PlainQuestion]) -> Optional[Decimal]:
    """The card's course policy scheme marks (scaled when scaled), else its
    max marks, else its paper's total (DEC-87)."""
    from modules.cp.assessment_scheme import build_assessment_components

    info = ((policy.raw_extraction or {}).get("auto_assessments") or {}).get(str(assessment.id)) if policy else None

    def positive(value) -> Optional[Decimal]:
        try:
            number = Decimal(str(value))
        except Exception:
            return None
        return number if number > 0 else None

    if info:
        if positive(info.get("scaled_marks")):
            return positive(info.get("scaled_marks"))
        components, _ = build_assessment_components(policy.assessment_scheme)
        same_row = [c for c in components if c.get("scheme_index") == info.get("scheme_index")]
        named = [c for c in same_row if c["name"].lower() == str(info.get("name") or "").lower()]
        component = (named or (same_row if len(same_row) == 1 else [None]))[0]
        if component is not None:
            marks = positive(component.get("scaled_marks")) or positive(component.get("total_marks"))
            if marks:
                return marks
    if positive(assessment.total_marks):
        return positive(assessment.total_marks)
    total = sum((q.max_marks for q in scored), Decimal(0))
    return total if total > 0 else None


def verify_class(db, class_id, *, build_workbooks: bool = True) -> Result:
    """Every check for one class (read-only)."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from models import Assessment, AttainmentCalculation, Class, COPOMapping, CoursePolicy
    from services import class_attainment_service, class_report_service, report_service
    from services.attainment_calc_service import CALCULATION_VERSION

    reader = _reader()
    klass = db.get(Class, class_id)
    result = Result(class_name=f"{klass.class_name}" if klass else str(class_id))
    policy = db.scalar(
        select(CoursePolicy).where(CoursePolicy.class_id == class_id).order_by(CoursePolicy.created_at.desc()).limit(1)
    )
    calcs = {
        c.assessment_id: c for c in db.scalars(
            select(AttainmentCalculation)
            .options(selectinload(AttainmentCalculation.question_attainments),
                     selectinload(AttainmentCalculation.co_attainments))
            .join(Assessment, Assessment.id == AttainmentCalculation.assessment_id)
            .where(Assessment.class_id == class_id)
        )
    }
    assessments = list(db.scalars(
        select(Assessment).where(Assessment.class_id == class_id)
        .order_by(Assessment.date.asc().nulls_last(), Assessment.created_at, Assessment.name)
    ))
    no_pycel = pycel_missing() if build_workbooks else None

    # Cards still to Generate (M2.6b): no calculation, or one from an old engine
    pending = Section("Cards without a calculation")
    for assessment in assessments:
        if is_tee_or_ica(assessment.name, assessment.type):
            continue
        calc = calcs.get(assessment.id)
        if calc is None:
            pending.add(Check(assessment.name, note=f"no calculation — press Generate on {assessment.name}",
                              status=TODO), compare=False)
        elif calc.calculation_version != CALCULATION_VERSION:
            pending.add(Check(assessment.name, stored=calc.calculation_version,
                              note=f"old engine version — press Generate on {assessment.name}", status=TODO),
                        compare=False)
    if pending.checks:
        result.sections.append(pending)

    class_cards = []
    for assessment in assessments:
        calc = calcs.get(assessment.id)
        if calc is None:
            continue
        section = Section(f"{assessment.name}")
        result.sections.append(section)
        if calc.calculation_version != CALCULATION_VERSION:
            section.add(diff("Engine version", f"regenerate {assessment.name}",
                             second=CALCULATION_VERSION, stored=calc.calculation_version), compare=False)
        questions, scored = _plain_questions(db, assessment)
        cells = _cells(db, calc.marks_upload_id)
        so = second_opinion_questions(questions, scored, cells)
        so_cos = second_opinion_cos(scored, so)

        # Several sets (DEC-112): each student with their own set's CO tags
        tags_by_set = _set_tags(assessment, scored)
        if tags_by_set:
            from models import StudentMarkSet

            primary = next((s.get("label") for s in assessment.qp_sets if s.get("primary")), None) or "A"
            chosen = dict(db.execute(
                select(StudentMarkSet.student_id, StudentMarkSet.set_label)
                .where(StudentMarkSet.marks_upload_id == calc.marks_upload_id)
            ).all())
            missing = [s for s in cells if s not in chosen]
            section.add(Check("Every student has a set", second=len(cells), stored=len(cells) - len(missing),
                              note=f"{len(missing)} student(s) without a set (scored with Set {primary})" if missing else "",
                              status=DIFF if missing else OK), compare=False)
            unknown = sorted({label for label in chosen.values() if label not in tags_by_set})
            if unknown:
                section.add(diff("Sets of the students", f"unknown set(s): {', '.join(unknown)}"), compare=False)
            student_set = {s: chosen.get(s, primary) if chosen.get(s, primary) in tags_by_set else primary for s in cells}
            set_results, so_cos = second_opinion_set_cos(questions, scored, cells, student_set, tags_by_set)
            stored_q_co = {
                (item["question_id"], item["co_code"]): item.get("percentage")
                for item in (calc.input_snapshot or {}).get("question_co") or []
            }
            for (qid, code), (_, _, pct) in sorted(set_results.items(), key=lambda kv: (numbers_of(scored).get(kv[0][0], ""), kv[0][1])):
                section.add(Check(f"{numbers_of(scored).get(qid, '?')} {code} (own set) %", second=pct,
                                  stored=stored_q_co.get((str(qid), code))))

        # B-06: no parent question carries marks or counts
        parent_ids = {q.parent_id for q in questions if q.parent_id is not None}
        numbers = {q.id: q.number for q in questions}
        for qa in calc.question_attainments:
            if qa.question_id in parent_ids:
                section.add(diff(f"{numbers.get(qa.question_id, '?')} (parent) has no counts",
                                 "B-06: a parent question carries counts", stored=qa.valid_student_count),
                            compare=False)

        stored_q = {}
        for qa in calc.question_attainments:
            stored_q.setdefault(qa.question_id, qa)
        workbook_q, workbook_co, compiler = ({}, {}, None)
        if no_pycel:
            section.add(skipped("Per-assessment report", no_pycel), compare=False)
        elif build_workbooks:
            try:
                content = report_service.build_report_bytes(db, reader, calc)
                workbook_q, workbook_co, compiler = _report_cells(content)
            except Exception as exc:
                section.add(skipped("Per-assessment report", why(exc)), compare=False)
        for q in scored:
            attempting, passing, pct = so[q.id]
            qa = stored_q.get(q.id)
            section.add(Check(f"{q.number} attempting", second=attempting,
                              stored=qa.valid_student_count if qa else None))
            section.add(Check(f"{q.number} passing", second=passing,
                              stored=qa.students_above_threshold if qa else None))
            workbook = _MISSING
            if compiler is not None:
                cell = workbook_q.get(q.number)
                workbook = _evaluate(compiler, "Attainment", cell) if cell else None
            section.add(Check(f"{q.number} %", second=pct,
                              stored=qa.attainment_percentage if qa else None, workbook=workbook))
        stored_cos = {ca.course_outcome.code: ca.attainment_percentage for ca in calc.co_attainments if ca.course_outcome}
        for code in sorted(set(so_cos) | set(stored_cos), key=lambda c: (len(c), c)):
            workbook = _MISSING
            if compiler is not None:
                cell = workbook_co.get(code)
                workbook = _evaluate(compiler, "Attainment", cell) if cell else None
            section.add(Check(f"{code} %", second=so_cos.get(code), stored=stored_cos.get(code), workbook=workbook))

        if not is_tee_or_ica(assessment.name, assessment.type):
            class_cards.append({"name": assessment.name, "weight": _weight(policy, assessment, scored), "cos": so_cos})

    # ── The class ──
    section = Section("Class")
    result.sections.append(section)
    dashboard = class_attainment_service.class_attainment(db, reader, class_id)
    for item in dashboard["assessments"]:
        if is_tee_or_ica(item["name"], item.get("type")):
            section.add(diff(f"{item['name']} not counted", "a TEE / ICA total is among the weights",
                             dashboard=item.get("weight")), compare=False)
    dash_weights = {a["name"]: a["weight"] for a in dashboard["assessments"] if a.get("generated")}
    for card in class_cards:
        section.add(Check(f"{card['name']} weight", second=card["weight"], dashboard=dash_weights.get(card["name"])))

    co_codes = [c["code"] for c in dashboard["course_outcomes"]]
    mappings = []
    if policy is not None:
        cos_by_id = {co.id: co.code for co in policy.course_outcomes}
        outcome_by_id = {o.id: o.code for o in [*policy.program_outcomes, *policy.program_specific_outcomes]}
        for m in db.scalars(select(COPOMapping).where(COPOMapping.course_policy_id == policy.id)):
            target = outcome_by_id.get(m.po_id or m.pso_id)
            if target and m.co_id in cos_by_id:
                mappings.append((cos_by_id[m.co_id], target, m.strength))
    so_co, so_outcomes = second_opinion_class(class_cards, co_codes, mappings)

    wb_cos, wb_outcomes, wb_cards, compiler = ({}, {}, [], None)
    counted, total = dashboard["assessments_counted"], dashboard["assessments_total"]
    if no_pycel:
        section.add(skipped("Class workbook", no_pycel), compare=False)
    elif build_workbooks and counted == 0:
        section.add(skipped("Class workbook", "no card has a calculation yet"), compare=False)
    elif build_workbooks:
        try:
            # Some cards not calculated: the class report is refused (409), so
            # build it from the calculated cards for checking only (M2.6b)
            _, content = class_report_service.build_class_workbook(
                db, reader, class_id, require_all=counted == total,
            )
            wb_cos, wb_outcomes, wb_cards, compiler = _class_workbook_cells(content)
            if counted < total:
                section.workbook_label = f"Workbook (partial: {counted} of {total} cards)"
        except Exception as exc:
            section.add(skipped("Class workbook", why(exc)), compare=False)
    for name in wb_cards:
        if is_tee_or_ica(name):
            section.add(diff(f"{name} in the ICA table", "a TEE / ICA total is in the workbook's weights"),
                        compare=False)

    def workbook_value(cells, code):
        if compiler is None:
            return _MISSING
        cell = cells.get(code)
        return _evaluate(compiler, "CO Attainment Analysis", cell) if cell else None

    for co in dashboard["course_outcomes"]:
        section.add(Check(f"Class {co['code']} %", second=so_co.get(co["code"]), dashboard=co["percentage"],
                          workbook=workbook_value(wb_cos, co["code"])))
    for outcome in [*dashboard["program_outcomes"], *dashboard["program_specific_outcomes"]]:
        section.add(Check(f"{outcome['code']} %", second=so_outcomes.get(outcome["code"]), dashboard=outcome["percentage"],
                          workbook=workbook_value(wb_outcomes, outcome["code"])))
    return result


def exit_code(result: Result) -> int:
    """0 when every check agrees, 1 when any differs."""
    return 1 if result.differences else 0


def find_class(db, ref: str, course: Optional[str] = None) -> list:
    """Classes matching an id or a slug (optionally within a course slug)."""
    from sqlalchemy import select

    from models import Class, Course

    try:
        klass = db.get(Class, uuid.UUID(ref))
        if klass is not None:
            return [klass]
    except ValueError:
        pass
    query = select(Class).where(Class.slug == ref)
    if course:
        query = query.join(Course, Course.id == Class.course_id).where(Course.slug == course)
    return list(db.scalars(query))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Verify a class's attainment numbers end to end (read-only).")
    parser.add_argument("--class", dest="class_ref", required=True, help="the class's slug or id")
    parser.add_argument("--course", help="the course's slug, when the class slug is not unique")
    parser.add_argument("--out", help="also write the markdown report to this file")
    args = parser.parse_args(argv)

    from config import load_root_env

    load_root_env()
    from sqlalchemy import text

    from database import SessionLocal

    hint = pycel_missing()
    if hint:
        print(f"Note: {hint}. The workbook checks are skipped.", file=sys.stderr)

    db = SessionLocal()
    try:
        db.execute(text("SET TRANSACTION READ ONLY"))
        matches = find_class(db, args.class_ref, args.course)
        if len(matches) != 1:
            print(f"{len(matches)} classes match '{args.class_ref}'"
                  + (" — add --course <course slug>." if len(matches) > 1 else "."), file=sys.stderr)
            return 2
        result = verify_class(db, matches[0].id)
    finally:
        db.rollback()
        db.close()
    report = result.markdown()
    print(report)
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
    return exit_code(result)


if __name__ == "__main__":
    sys.exit(main())
