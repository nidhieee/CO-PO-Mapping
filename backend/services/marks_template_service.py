"""Marks template download and strict template upload (T3.2 / T3.3, DEC-79–DEC-82).

  * `build_marks_template` — GET /assessments/{id}/marks-template.xlsx: one
    column per scorable (leaf) question of the verified question paper, in
    paper order (marks-only assessments: one "Marks" column), signed _meta.
  * `upload_marks_template` — POST /assessments/{id}/marks-uploads: only a
    template AttainX made for this assessment, from the question paper as
    it is verified now, is accepted. Every row is checked and every problem
    reported with its cell; `dry_run` stops there, otherwise (no errors) the
    students and marks are saved in the caller's transaction.

Stored as entered: blank = NULL, 0 = 0, AB = NULL with student_marks.absent.
What counts as attempted is the engine's rule (engine.attempt_marks, M2.3c):
a blank inside a question the student answered is 0, a fully blank optional
question is not attempted, AB with no number = absent; the preview's
"attempted" counts use the same rule (M2.4b). Rows without a SAP ID and without marks
are ignored. The file's Final column is never read; the app works it out
(`final_score`). Students are keyed by SAP ID within the class (DEC-79).

The old heuristic parser stays in marks_upload_service as an internal
function; no route uses it.
"""

import concurrent.futures
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import config
from models import (
    Assessment, AssessmentCourseOutcome, Class, Course, CourseOutcome, CoursePolicy, Document, MarksUpload, Question,
    Student, StudentMark, StudentMarkSet, User,
)
from modules.attainment import engine
from modules.marks import marks_template as tpl
from modules.qp.qp_sets import set_labels, sets_note
from services import audit, marks_review_service, workflow
from services.assessment_service import get_assessment
from services.errors import ConfigurationError, ConflictError, ParsingFailureError
from services.file_utils import guess_mime_type, sha256_hex
from services.marks_upload_service import (
    _MARKS_DELETED_LABELS, _wipe_assessment_marks_and_dependents, get_replace_impact,
)
from services.question_numbers import group_label, outcome_sort_key
from services.review_validation import load_question_paper, question_paper_total

TEMPLATE_REJECTION_MESSAGE = (
    "Use the template downloaded from AttainX for this assessment and upload the same file after filling it in."
)
NOT_TEMPLATE_MESSAGE = TEMPLATE_REJECTION_MESSAGE
BAD_SIGNATURE_MESSAGE = TEMPLATE_REJECTION_MESSAGE
OTHER_ASSESSMENT_MESSAGE = TEMPLATE_REJECTION_MESSAGE
STALE_MESSAGE = TEMPLATE_REJECTION_MESSAGE
STALE_MARKS_ONLY_MESSAGE = TEMPLATE_REJECTION_MESSAGE
NO_MAX_MARKS_MESSAGE = "Set this assessment's max marks first, then download the template."

# The question row that holds a marks-only assessment's marks (created on
# the first upload; never shown as a question paper)
MARKS_ONLY_FLAG = "marks_only_total"
MARKS_ONLY_LABEL = "Marks"


# ── What the template is made of ────────────────────────────────────────────

@dataclass
class _Paper:
    spec: tpl.TemplateSpec
    questions: list[Optional[Question]]   # per column; None = the marks-only column (not created yet)
    # per column: (its top-level question, in an optional group) — the attempt rule's units
    units: Optional[list[tuple[str, bool]]] = None


def _signing_key() -> str:
    key = config.get_template_signing_key()
    if not key:
        raise ConfigurationError(
            "Marks templates are not set up: TEMPLATE_SIGNING_KEY is missing from .env. Run `npm run setup`."
        )
    return key


def _utc_text(moment: Optional[datetime]) -> str:
    if moment is None:
        return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat()


def _verified_at(db: Session, assessment: Assessment) -> str:
    """When what the template is built from was verified: the question
    paper, or for a marks-only assessment the class's course policy."""
    if workflow.is_marks_only(assessment):
        return _utc_text(db.scalar(
            select(CoursePolicy.reviewed_at).where(CoursePolicy.class_id == assessment.class_id).limit(1)
        ))
    return _utc_text(assessment.qp_reviewed_at)


def _label(question_no: str) -> str:
    text = (question_no or "").strip()
    return f"Q{text}" if text[:1].isdigit() else text


def _class_text(cls: Class) -> str:
    parts = [cls.class_name]
    if cls.division:
        parts.append(f"Div {cls.division}")
    if cls.semester:
        parts.append(f"Sem {cls.semester}")
    parts.append(cls.academic_year)
    return " · ".join(p for p in parts if p)


def _marks_only_question(db: Session, assessment_id: UUID) -> Optional[Question]:
    return db.scalar(select(Question).where(
        Question.assessment_id == assessment_id,
        Question.raw_data[MARKS_ONLY_FLAG].astext == "true",
    ))


def _paper(db: Session, assessment: Assessment) -> _Paper:
    cls = db.get(Class, assessment.class_id)
    course = db.get(Course, cls.course_id)
    common = dict(
        assessment_id=str(assessment.id),
        exam=assessment.name,
        course=f"{course.name} ({course.code})",
        class_text=_class_text(cls),
        verified_at=_verified_at(db, assessment),
        # One template for every set of the paper (M2.5): the note names them
        sets_note=sets_note(assessment.qp_sets) or "",
        # Several sets: a Set column, each student with their own set's COs (M2.5b)
        sets=set_labels(assessment.qp_sets),
    )
    if workflow.is_marks_only(assessment):
        if assessment.total_marks is None or Decimal(assessment.total_marks) <= 0:
            raise ConflictError(NO_MAX_MARKS_MESSAGE)
        total = Decimal(assessment.total_marks)
        # The card's COs (the course policy's table, else all COs; M2.4) in the CO cell (NEW-22)
        codes = sorted(
            db.scalars(
                select(CourseOutcome.code)
                .join(AssessmentCourseOutcome, AssessmentCourseOutcome.co_id == CourseOutcome.id)
                .where(AssessmentCourseOutcome.assessment_id == assessment.id)
            ),
            key=outcome_sort_key,
        )
        column = tpl.TemplateColumn(
            id=tpl.MARKS_ONLY_COLUMN_ID, label=MARKS_ONLY_LABEL, max_marks=total, co=", ".join(codes),
        )
        spec = tpl.TemplateSpec(total_marks=total, columns=[column], compulsory=[0], **common)
        return _Paper(spec=spec, questions=[_marks_only_question(db, assessment.id)], units=[(MARKS_ONLY_LABEL, False)])

    questions, groups = load_question_paper(db, assessment.id)
    # Columns a legacy (pre-template) upload added for whole-question totals are not part of the paper
    questions = [q for q in questions if not (q.raw_data or {}).get("is_parent_total")]
    ids = {q.id for q in questions}
    parent_of = {q.id: (q.parent_question_id if q.parent_question_id in ids else None) for q in questions}
    with_children = {p for p in parent_of.values() if p is not None}
    leaves = [q for q in questions if q.id not in with_children]

    def lineage(q_id: UUID) -> list[UUID]:
        chain = [q_id]
        while parent_of.get(chain[-1]) is not None:
            chain.append(parent_of[chain[-1]])
        return chain

    column_of = {leaf.id: i for i, leaf in enumerate(leaves)}
    covered: set[int] = set()
    spec_groups: list[tpl.TemplateGroup] = []
    notes: dict[int, str] = {}
    for group in groups:
        members = [q for q in questions if q.group_id == group.id]
        if not members:
            continue
        member_cols = [
            [column_of[leaf.id] for leaf in leaves if m.id in lineage(leaf.id)] for m in members
        ]
        # The same label the review shows (NEW-11)
        label = group_label([m.question_no for m in members])
        spec_groups.append(tpl.TemplateGroup(label=label, choose_count=group.choose_count, members=member_cols))
        for cols in member_cols:
            for c in cols:
                covered.add(c)
                notes[c] = f"Optional: {label}, any {group.choose_count}"

    columns = []
    for i, leaf in enumerate(leaves):
        codes = sorted(
            {m.course_outcome.code for m in leaf.co_mappings if m.course_outcome is not None},
            key=lambda c: (len(c), c),
        )
        columns.append(tpl.TemplateColumn(
            id=str(leaf.id), label=_label(leaf.question_no), max_marks=Decimal(leaf.max_marks or 0),
            co=", ".join(codes), note=notes.get(i, ""),
        ))
    spec = tpl.TemplateSpec(
        total_marks=question_paper_total(questions, groups),
        columns=columns,
        compulsory=[i for i in range(len(leaves)) if i not in covered],
        groups=spec_groups,
        **common,
    )
    by_id = {q.id: q for q in questions}
    units = []
    for leaf in leaves:
        root = by_id[lineage(leaf.id)[-1]]
        units.append((root.question_no, root.group_id is not None))
    return _Paper(spec=spec, questions=list(leaves), units=units)


def _file_part(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", (text or "").strip()).strip("-") or "x"


def build_marks_template(db: Session, user: User, assessment_id: UUID) -> tuple[bytes, str]:
    """(xlsx bytes, file name). Owner / admin (others 404); needs a verified
    question paper (marks-only: the verified course policy)."""
    assessment = get_assessment(db, user, assessment_id)
    workflow.require_marks_upload_allowed(db, assessment)
    key = _signing_key()
    paper = _paper(db, assessment)
    cls = db.get(Class, assessment.class_id)
    course = db.get(Course, cls.course_id)
    name = (
        f"AttainX_{_file_part(course.code)}_{_file_part(cls.abbreviation or cls.class_name)}"
        f"_{_file_part(assessment.name)}.xlsx"
    )
    return tpl.build_template(paper.spec, key), name


# ── Reading and checking an upload ──────────────────────────────────────────

def _issue(cell: str, message: str) -> dict:
    return {"cell": cell, "message": f"{cell}: {message}"}


def _sap_text(value) -> Optional[str]:
    """The SAP ID as typed: None when blank; numbers Excel stored as numbers
    come back as their digits."""
    if value is None:
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    text = str(value).strip()
    return text or None


def _plain_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


_ABSENT = "AB"


def _mark(value):
    """-> ("blank", None) | ("absent", None) | ("number", Decimal) | ("bad", text)."""
    if value is None:
        return "blank", None
    if isinstance(value, bool):
        return "bad", str(value)
    if isinstance(value, (int, float)):
        return "number", Decimal(str(value))
    text = str(value).strip()
    if not text:
        return "blank", None
    if text.upper() == _ABSENT:
        return "absent", None
    try:
        number = Decimal(text)
    except InvalidOperation:
        return "bad", text
    if not number.is_finite():
        return "bad", text
    return "number", number


def _check_identity(read: tpl.ReadTemplate, assessment: Assessment, paper: _Paper, key: str) -> list[int]:
    """Signature, assessment and freshness: anything wrong rejects the file whole (422).

    Returns, per column of the paper (question-number order), its column in
    the file: columns are matched by the question ids in _meta, not by
    position, so a template downloaded while the paper was in another order
    (before NEW-19) still uploads."""
    if not tpl.signature_ok(read, key):
        raise ParsingFailureError(BAD_SIGNATURE_MESSAGE, details={"code": "BAD_SIGNATURE"})
    if read.meta.get("assessment_id") != str(assessment.id):
        raise ParsingFailureError(OTHER_ASSESSMENT_MESSAGE, details={"code": "OTHER_ASSESSMENT"})
    stale = STALE_MARKS_ONLY_MESSAGE if workflow.is_marks_only(assessment) else STALE_MESSAGE
    expected_ids = [c.id for c in paper.spec.columns]
    file_ids = [x for x in (read.meta.get("question_ids") or "").split(",") if x]
    if (
        read.meta.get("verified_at") != paper.spec.verified_at
        or len(file_ids) != len(expected_ids) or set(file_ids) != set(expected_ids)
        # Sets added or removed since the download: the Set column differs
        or [x for x in (read.meta.get("sets") or "").split(",") if x] != (paper.spec.sets if paper.spec.has_sets else [])
    ):
        raise ParsingFailureError(stale, details={"code": "STALE_TEMPLATE"})
    return [file_ids.index(qid) for qid in expected_ids]


def _fmt(d: Decimal) -> str:
    return tpl.number_text(d)


def _check_rows(read: tpl.ReadTemplate, paper: _Paper, positions: Optional[list[int]] = None) -> dict:
    """Every problem, with its cell. Returns the students to save and the report.
    `positions`: per paper column, its column in the file (from _check_identity);
    the students' cells come back in the paper's order."""
    from openpyxl.utils import get_column_letter

    spec = paper.spec
    n = len(spec.columns)
    positions = list(range(n)) if positions is None else positions
    errors: list[dict] = []
    warnings: list[dict] = []

    # Header row unchanged (the sheet is protected; this catches edits anyway),
    # each question column labelled as the question its id in _meta is
    file_labels: list[str] = [""] * n
    for i, column in enumerate(spec.columns):
        file_labels[positions[i]] = column.label
    expected = [*spec.fixed_headers, *file_labels, tpl.FINAL_HEADER]
    for i, want in enumerate(expected):
        found = read.header[i] if i < len(read.header) else None
        if str(found or "").strip() != want:
            errors.append(_issue(
                f"{get_column_letter(i + 1)}{tpl.HEADER_ROW}",
                f"this column should be \"{want}\". Don't insert, remove or move columns.",
            ))

    absent = [0] * n
    students: list[dict] = []
    seen_sap: dict[str, int] = {}
    ignored = 0
    for row in read.rows:
        r = row.row
        sap = _sap_text(row.sap)
        kinds = [_mark(row.cells[positions[i]] if positions[i] < len(row.cells) else None) for i in range(n)]
        has_marks = any(kind != "blank" for kind, _ in kinds)
        if sap is None and not has_marks:
            ignored += 1 if (_plain_text(row.name) or _plain_text(row.roll)) else 0
            continue
        row_errors = 0
        if sap is None:
            errors.append(_issue(f"A{r}", "the SAP ID is missing."))
            row_errors += 1
        elif not sap.isdigit():
            errors.append(_issue(f"A{r}", f"SAP ID \"{sap}\" can only contain digits."))
            row_errors += 1
        elif sap in seen_sap:
            errors.append(_issue(f"A{r}", f"SAP ID {sap} is also on row {seen_sap[sap]}."))
            row_errors += 1
        else:
            seen_sap[sap] = r
        name = _plain_text(row.name)
        if not name:
            warnings.append(_issue(f"C{r}", "the name is blank."))

        values: list[Optional[float]] = []
        cells: list[tuple[Optional[Decimal], bool]] = []
        for i, (kind, value) in enumerate(kinds):
            ref = f"{get_column_letter(spec.first_col + positions[i])}{r}"
            mx = spec.columns[i].max_marks
            if kind == "bad":
                errors.append(_issue(ref, f"\"{value}\" is not a mark. Enter a number, AB (absent) or leave it blank."))
                row_errors += 1
                cells.append((None, False)); values.append(None)
            elif kind == "number" and value < 0:
                errors.append(_issue(ref, f"{_fmt(value)} is less than 0."))
                row_errors += 1
                cells.append((None, False)); values.append(None)
            elif kind == "number" and value > mx:
                errors.append(_issue(ref, f"{_fmt(value)} is more than the max {_fmt(mx)}."))
                row_errors += 1
                cells.append((None, False)); values.append(None)
            elif kind == "number":
                cells.append((value, False)); values.append(float(value))
            elif kind == "absent":
                absent[i] += 1
                cells.append((None, True)); values.append(None)
            else:
                cells.append((None, False)); values.append(None)

        for group in spec.groups:
            tried = sum(1 for cols in group.members if any(values[c] is not None for c in cols))
            if tried > group.choose_count:
                warnings.append(_issue(
                    f"Row {r}",
                    f"attempted {tried} of {group.label} (any {group.choose_count}); the best {group.choose_count} count.",
                ))
        # The student's set, required on a several-set paper (M2.5b)
        set_label = None
        if spec.has_sets:
            set_label = _plain_text(row.set_label).upper() or None
            set_ref = f"{get_column_letter(tpl.SET_COL)}{r}"
            if set_label is None and not has_marks:
                set_label = spec.sets[0]          # no marks at all: the primary set
            elif set_label is None:
                errors.append(_issue(set_ref, f"the set is missing. Write {', '.join(spec.sets)}."))
                row_errors += 1
            elif set_label not in spec.sets:
                errors.append(_issue(set_ref, f"\"{set_label}\" is not a set of this paper ({', '.join(spec.sets)})."))
                row_errors += 1
                set_label = None
        if sap is not None and sap.isdigit():
            students.append({
                "row": r, "sap_id": sap, "roll_no": _plain_text(row.roll) or None, "name": name,
                "cells": cells, "final": tpl.final_score(values, spec.compulsory, spec.groups),
                "has_errors": row_errors > 0, "set_label": set_label,
            })
    # Attempted per column by the engine's rule (per top-level question, M2.3c / NEW-22)
    units = paper.units or [(c.label, False) for c in spec.columns]
    engine_questions = [
        engine.EngineQuestion(id=i, max_marks=c.max_marks, unit=units[i][0], optional=units[i][1])
        for i, c in enumerate(spec.columns)
    ]
    rows_cells = [
        {i: (engine.ABSENT if is_absent else value) for i, (value, is_absent) in enumerate(s["cells"])}
        for s in students
    ]
    counted = engine.attempt_marks(engine_questions, rows_cells)
    attempted = [sum(1 for v in counted[i] if v is not None) for i in range(n)]
    return {
        "errors": errors, "warnings": warnings, "students": students, "ignored_rows": ignored,
        "attempted": attempted, "absent": absent,
    }


def _parse(content: bytes) -> tpl.ReadTemplate:
    timeout_seconds = config.get_marks_parse_timeout_seconds()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(tpl.read_template, content)
        try:
            return future.result(timeout=timeout_seconds)
        except concurrent.futures.TimeoutError:
            raise ParsingFailureError(
                f"Reading the marks file took longer than {timeout_seconds} seconds. Check the file and try again."
            )
        except tpl.NotATemplate:
            raise ParsingFailureError(NOT_TEMPLATE_MESSAGE, details={"code": "NOT_TEMPLATE"})


def _existing_students(db: Session, class_id: UUID, saps: list[str]) -> dict[str, Student]:
    """Students of the class with these SAP IDs — by sap_id, or (older rows
    without one) by an identifier equal to it."""
    if not saps:
        return {}
    found: dict[str, Student] = {}
    for s in db.scalars(select(Student).where(
        Student.class_id == class_id,
        or_(Student.sap_id.in_(saps), Student.student_identifier.in_(saps)),
    )):
        key = s.sap_id or s.student_identifier
        if s.sap_id or key not in found:
            found[key] = s
    return found


def upload_marks_template(
    db: Session, user: User, *, assessment_id: UUID, content: bytes, filename: str,
    dry_run: bool, replace: bool = False,
) -> dict:
    """The dry-run preview, or (dry_run False) the saved upload:
    {"preview": {...}, "marks_upload": MarksUpload | None}. A commit with
    errors raises 422 with the preview in error.details."""
    assessment = get_assessment(db, user, assessment_id)
    marks_review_service.require_marks_unlocked(assessment)
    workflow.require_marks_upload_allowed(db, assessment)
    existing_upload_count = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.assessment_id == assessment_id)
    ) or 0
    if not dry_run and existing_upload_count > 0 and not replace:
        raise ConflictError("This assessment already has a marks upload. Replace it instead.")

    key = _signing_key()
    read = _parse(content)
    paper = _paper(db, assessment)
    positions = _check_identity(read, assessment, paper, key)
    checked = _check_rows(read, paper, positions)

    existing = _existing_students(db, assessment.class_id, [s["sap_id"] for s in checked["students"]])
    new_count = sum(1 for s in checked["students"] if s["sap_id"] not in existing)
    preview = {
        "students_found": len(checked["students"]),
        "new_students": new_count,
        "existing_students": len(checked["students"]) - new_count,
        "ignored_rows": checked["ignored_rows"],
        "questions": [
            {"label": c.label, "max_marks": float(c.max_marks), "co": c.co,
             "attempted": checked["attempted"][i], "absent": checked["absent"][i]}
            for i, c in enumerate(paper.spec.columns)
        ],
        "errors": checked["errors"],
        "warnings": checked["warnings"],
        "can_save": not checked["errors"] and bool(checked["students"]),
        "replaces_existing": existing_upload_count > 0,
        # Students per set on a several-set paper (M2.5b)
        "sets": (
            {label: sum(1 for s in checked["students"] if s.get("set_label") == label) for label in paper.spec.sets}
            if paper.spec.has_sets else None
        ),
        # The fill-in note differs for a no-paper card (NEW-22)
        "marks_only": workflow.is_marks_only(assessment),
    }
    if not checked["students"] and not checked["errors"]:
        preview["errors"] = [{"cell": "", "message": "The template has no students. Fill in at least one row."}]
        preview["can_save"] = False
    if dry_run:
        return {"preview": preview, "marks_upload": None}
    if preview["errors"]:
        count = len(preview["errors"])
        raise ParsingFailureError(
            f"The marks file has {count} problem{'s' if count != 1 else ''}. Fix {'them' if count != 1 else 'it'} and upload again.",
            details={"errors": preview["errors"], "warnings": preview["warnings"]},
        )
    marks_upload, saved = _commit(
        db, user, assessment, paper, checked, existing, content=content, filename=filename,
        replacing=existing_upload_count > 0,
    )
    preview["updated_students"] = saved["updated"]
    preview["marks_saved"] = saved["marks"]
    return {"preview": preview, "marks_upload": marks_upload}


def _commit(
    db: Session, user: User, assessment: Assessment, paper: _Paper, checked: dict,
    existing: dict[str, Student], *, content: bytes, filename: str, replacing: bool,
) -> tuple[MarksUpload, dict]:
    marks_deleted = None
    if replacing:
        marks_deleted = get_replace_impact(db, user, assessment.id)
        _wipe_assessment_marks_and_dependents(db, assessment.id)

    questions = list(paper.questions)
    if workflow.is_marks_only(assessment):
        question = questions[0]
        total = paper.spec.columns[0].max_marks
        if question is None:
            question = Question(
                assessment_id=assessment.id, class_id=assessment.class_id,
                question_no=MARKS_ONLY_LABEL, max_marks=total, display_order=0,
                is_compulsory=True, raw_data={MARKS_ONLY_FLAG: True},
            )
            db.add(question)
            db.flush()
        elif Decimal(question.max_marks) != total:
            question.max_marks = total
        questions = [question]

    file_hash = sha256_hex(content)
    document = Document(
        class_id=assessment.class_id, document_type="MARKS", file_name=filename,
        mime_type=guess_mime_type(filename), file_size=len(content), sha256_hash=file_hash,
    )
    db.add(document)
    db.flush()
    warning_texts = [w["message"] for w in checked["warnings"]]
    marks_upload = MarksUpload(
        assessment_id=assessment.id, class_id=assessment.class_id, document_id=document.id,
        template_version=tpl.TEMPLATE_VERSION, file_hash=file_hash, status="VALIDATED",
        validation_result={tpl.MARKS_SHEET: {
            "valid": True, "errors": [], "warnings": warning_texts,
            "skipped_row_count": checked["ignored_rows"], "template": True,
        }},
    )
    db.add(marks_upload)
    db.flush()

    created = updated = mark_count = 0
    for entry in checked["students"]:
        student = existing.get(entry["sap_id"])
        if student is None:
            student = Student(
                class_id=assessment.class_id, student_identifier=entry["sap_id"], sap_id=entry["sap_id"],
                roll_no=entry["roll_no"], name=entry["name"],
            )
            db.add(student)
            created += 1
        else:
            changed = False
            if student.sap_id is None:
                student.sap_id = entry["sap_id"]
            if entry["roll_no"] and entry["roll_no"] != student.roll_no:
                student.roll_no, changed = entry["roll_no"], True
            if entry["name"] and entry["name"] != student.name:
                student.name, changed = entry["name"], True
            updated += 1 if changed else 0
        db.flush()
        if entry.get("set_label"):
            db.add(StudentMarkSet(
                marks_upload_id=marks_upload.id, student_id=student.id, assessment_id=assessment.id,
                class_id=assessment.class_id, set_label=entry["set_label"],
            ))
        for question, (value, is_absent) in zip(questions, entry["cells"]):
            db.add(StudentMark(
                marks_upload_id=marks_upload.id, student_id=student.id, question_id=question.id,
                assessment_id=assessment.id, class_id=assessment.class_id, marks=value, absent=is_absent,
            ))
            mark_count += 1
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Two rows of the marks file are for the same student.") from exc

    marks_review_service.reset_marks_review(assessment)
    db.flush()
    from services.class_service import sync_class_strength_from_marks
    sync_class_strength_from_marks(db, assessment.class_id)

    students = len(checked["students"])
    saved = f"{students} students ({created} new), {mark_count} marks"
    if replacing:
        taken = audit.counts_text(marks_deleted or {}, _MARKS_DELETED_LABELS)
        summary = f"Replaced marks ({saved})" + (f" — deleted {taken}" if taken else "")
    else:
        summary = f"Uploaded marks — {saved}"
    # Counts only: never the marks themselves, never a student's name or id
    audit.record(
        db, user, "marks.replace" if replacing else "marks.upload", assessment,
        before={"deleted": marks_deleted} if replacing else None,
        after={
            "marks_upload_id": marks_upload.id, "file_name": filename, "template_version": tpl.TEMPLATE_VERSION,
            "students": students, "new_students": created, "updated_students": updated,
            "marks": mark_count, "warnings": len(warning_texts),
        },
        summary=summary,
    )
    return marks_upload, {"created": created, "updated": updated, "marks": mark_count}


# ── Final for the review grid ───────────────────────────────────────────────

def final_scores(db: Session, assessment: Assessment, marks_by_student: dict[UUID, dict[UUID, Optional[float]]]) -> dict[UUID, float]:
    """The app's Final per student, from the stored marks (same rule as the template)."""
    try:
        paper = _paper(db, assessment)
    except ConflictError:
        return {}
    if workflow.is_marks_only(assessment):
        q = _marks_only_question(db, assessment.id)
        ids = [q.id if q else None]
    else:
        ids = [q.id for q in paper.questions]
    out = {}
    for student_id, marks in marks_by_student.items():
        values = [marks.get(i) if i is not None else None for i in ids]
        out[student_id] = tpl.final_score(values, paper.spec.compulsory, paper.spec.groups)
    return out


def final_rule(db: Session, assessment: Assessment, question_ids: list[UUID]) -> Optional[dict]:
    """The Final rule in terms of the review grid's columns (`question_ids`
    order), so the review can recompute Final while marks are edited:
    {"compulsory": [index], "groups": [{"label", "choose_count", "members": [[index]]}]}.
    None when the grid's columns are not the template's (e.g. a legacy upload)."""
    try:
        paper = _paper(db, assessment)
    except ConflictError:
        return None
    if workflow.is_marks_only(assessment):
        q = _marks_only_question(db, assessment.id)
        ids = [q.id if q else None]
    else:
        ids = [q.id for q in paper.questions]
    position = {qid: i for i, qid in enumerate(question_ids)}
    if any(i not in position for i in ids):
        return None
    at = lambda column: position[ids[column]]  # noqa: E731
    return {
        "compulsory": [at(c) for c in paper.spec.compulsory],
        "groups": [
            {"label": g.label, "choose_count": g.choose_count, "members": [[at(c) for c in cols] for cols in g.members]}
            for g in paper.spec.groups
        ],
    }


# ── Import warnings after a correction (T4.1, fixes the T3.4 gap) ───────────

def refresh_import_warnings(db: Session, assessment: Assessment, upload: MarksUpload) -> None:
    """Works the upload's import warnings out again from the marks as they are
    now, after a correction in the app (marks_edit_service): a blank name, and
    more optional questions attempted than the group allows. Rows of the file
    mean nothing any more, so each warning names the student's SAP ID. Only
    template uploads; flushes only."""
    sheet = (upload.validation_result or {}).get(tpl.MARKS_SHEET)
    if not isinstance(sheet, dict) or not sheet.get("template"):
        return
    try:
        paper = _paper(db, assessment)
    except ConflictError:
        return
    if workflow.is_marks_only(assessment):
        q = _marks_only_question(db, assessment.id)
        ids = [q.id if q else None]
    else:
        ids = [q.id for q in paper.questions]

    values: dict[UUID, dict[UUID, Optional[float]]] = {}
    for student_id, question_id, mark in db.execute(
        select(StudentMark.student_id, StudentMark.question_id, StudentMark.marks)
        .where(StudentMark.marks_upload_id == upload.id)
    ):
        values.setdefault(student_id, {})[question_id] = float(mark) if mark is not None else None
    students = sorted(
        db.scalars(select(Student).where(Student.id.in_(list(values)))) if values else [],
        key=lambda s: (s.sap_id or s.student_identifier or ""),
    )
    warnings: list[str] = []
    for student in students:
        label = f"SAP {student.sap_id}" if student.sap_id else student.student_identifier
        if not (student.name or "").strip():
            warnings.append(f"{label}: the name is blank.")
        row = [values[student.id].get(i) if i is not None else None for i in ids]
        for group in paper.spec.groups:
            tried = sum(1 for cols in group.members if any(row[c] is not None for c in cols))
            if tried > group.choose_count:
                warnings.append(
                    f"{label}: attempted {tried} of {group.label} (any {group.choose_count}); "
                    f"the best {group.choose_count} count."
                )
    if warnings == list(sheet.get("warnings") or []):
        return
    upload.validation_result = {**upload.validation_result, tpl.MARKS_SHEET: {**sheet, "warnings": warnings}}
    db.flush()
