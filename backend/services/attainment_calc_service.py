"""Attainment calculation (Generate) — engine v3, the DLD template method
(T4.1, DEC-84–DEC-90). The formulas live in modules/attainment/engine.py as
pure functions; this module loads the verified rows, runs them and stores
the result:

  * one QuestionAttainment row per (leaf question, CO): attempted
    (`valid_student_count`), attained (`students_above_threshold`) and the
    question % (`attainment_percentage`, NULL when nobody attempted it);
  * one COAttainment row per CO that has a value: the assessment CO %.

Only leaf questions count (a question with sub-parts is scored through
them, DEC-67); a mark is a number, blank or AB. Attempts are decided per
student and top-level question (engine.attempt_marks, M2.3c, DEC-107):
AB and no number = absent; any answered part -> its blank parts are 0; a compulsory
question left blank is 0; a fully blank optional question is not
attempted. A marks-only assessment's single "Marks" column is one
compulsory question (blank = 0) and counts for the COs tested on its card
(all the CP's COs by default).

One calculation per assessment: Generate replaces the previous one with its
results and reports, in the same transaction (T0.4). Values are stored at
full precision; rounding is for display only.
"""

import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import (
    AttainmentCalculation,
    COAttainment,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
    StudentMark,
    StudentMarkSet,
    User,
)
from modules.attainment import engine
from services import access, audit, workflow
from services.question_numbers import question_path, sort_questions
from services.assessment_service import get_assessment
from services.errors import CalculationFailureError, NotFoundError, OwnershipMismatchError
from services.marks_upload_service import get_marks_upload

NOT_ON_THE_PAPER_MESSAGE = (
    "These marks are not entered against the paper's questions (an upload from before the "
    "marks template). Replace them using the template, then generate."
)
NOTHING_ATTEMPTED_MESSAGE = "No student attempted a question tagged with a CO, so there is nothing to calculate."

CALCULATION_VERSION = engine.ENGINE_VERSION
# Stored on each calculation as a percentage of the max marks (40)
THRESHOLD_PCT = engine.ATTAINMENT_THRESHOLD * 100


def scored_questions(db: Session, assessment) -> list[Question]:
    """The questions marks are entered for, in question-number order (NEW-19):
    the leaves (a legacy upload's whole-question total columns are not part
    of the paper), or a marks-only assessment's "Marks" row."""
    from services.marks_template_service import MARKS_ONLY_FLAG

    questions = sort_questions(db.scalars(
        select(Question).where(Question.assessment_id == assessment.id)
        .options(selectinload(Question.co_mappings))
    ))
    if workflow.is_marks_only(assessment):
        return [q for q in questions if (q.raw_data or {}).get(MARKS_ONLY_FLAG)]
    parents = {q.parent_question_id for q in questions if q.parent_question_id is not None}
    return [q for q in questions if q.id not in parents and not (q.raw_data or {}).get("is_parent_total")]


def attempt_units(db: Session, assessment, leaves: list[Question]) -> dict[UUID, tuple[str, bool]]:
    """Per scored question, the top-level question it belongs to (its label,
    "Q4" for Q4(b)(ii)) and whether that question is in an optional group:
    what the attempt rule works on (engine v3, M2.3c). A marks-only card's
    "Marks" row is its own compulsory question."""
    rows = {q.id: q for q in db.scalars(select(Question).where(Question.assessment_id == assessment.id))}
    out: dict[UUID, tuple[str, bool]] = {}
    for leaf in leaves:
        root, seen = leaf, {leaf.id}
        while root.parent_question_id in rows and root.parent_question_id not in seen:
            seen.add(root.parent_question_id)
            root = rows[root.parent_question_id]
        # A sub-part saved without its parent row: its number's first level
        path = question_path(root.question_no)
        label = root.question_no if root.parent_question_id is None and (not path or len(path) == 1) else (
            f"Q{path[0]}" if path else root.question_no
        )
        out[leaf.id] = (label, root.group_id is not None)
    return out


def engine_questions_of(db: Session, assessment, questions: list[Question]) -> list[engine.EngineQuestion]:
    units = attempt_units(db, assessment, questions)
    return [
        engine.EngineQuestion(
            id=q.id, max_marks=Decimal(q.max_marks), co_ids=tuple(m.co_id for m in q.co_mappings),
            unit=units[q.id][0], optional=units[q.id][1],
        )
        for q in questions
    ]


def student_cells(db: Session, marks_upload_id: UUID) -> dict[UUID, dict[UUID, object]]:
    """Per student of the upload, {question id: Decimal, None (blank) or
    engine.ABSENT}: the input of engine.attempt_marks."""
    cells: dict[UUID, dict[UUID, object]] = {}
    for student_id, question_id, mark, absent in db.execute(
        select(StudentMark.student_id, StudentMark.question_id, StudentMark.marks, StudentMark.absent)
        .where(StudentMark.marks_upload_id == marks_upload_id)
    ):
        cells.setdefault(student_id, {})[question_id] = (
            engine.ABSENT if absent else (Decimal(mark) if mark is not None else None)
        )
    return cells


def primary_set_label(assessment) -> str:
    sets = assessment.qp_sets or []
    return next((s.get("label") for s in sets if s.get("primary")), None) or "A"


def set_tags(assessment, questions: list[Question]) -> Optional[dict[str, dict]]:
    """Each set's CO codes per scored question, {label: {question id: [codes]}}
    (M2.5b): the primary's from the questions' own tags, another set's
    matched by question number. None when the card has one set."""
    from modules.marks.marks_normalizer import normalize_question_id

    sets = [s for s in (assessment.qp_sets or []) if s.get("label")]
    if len(sets) < 2:
        return None
    primary = primary_set_label(assessment)
    out: dict[str, dict] = {primary: {
        q.id: sorted({m.course_outcome.code for m in q.co_mappings if m.course_outcome is not None},
                     key=lambda c: (len(c), c))
        for q in questions
    }}
    by_key = {(normalize_question_id(q.question_no) or q.question_no): q.id for q in questions}
    for entry in sets:
        if entry.get("primary"):
            continue
        tags: dict = {}
        for item in entry.get("questions") or []:
            qid = by_key.get(normalize_question_id(item.get("question_no")) or item.get("question_no"))
            if qid is not None:
                tags[qid] = list(item.get("co_codes") or [])
        out[entry["label"]] = tags
    return out


def student_set_labels(db: Session, marks_upload_id: UUID) -> dict[UUID, str]:
    """Each student's set for an upload (M2.5b); empty for a one-set card."""
    return dict(db.execute(
        select(StudentMarkSet.student_id, StudentMarkSet.set_label)
        .where(StudentMarkSet.marks_upload_id == marks_upload_id)
    ).all())


def _policy_cos(db: Session, assessment) -> list:
    from models import CourseOutcome, CoursePolicy

    policy_id = db.scalar(
        select(CoursePolicy.id).where(CoursePolicy.class_id == assessment.class_id)
        .order_by(CoursePolicy.created_at.desc()).limit(1)
    )
    return list(db.scalars(select(CourseOutcome).where(CourseOutcome.course_policy_id == policy_id))) if policy_id else []


def _sync_marks_only_cos(db: Session, assessment, question: Question) -> None:
    """The "Marks" row is tagged with exactly the card's COs tested."""
    wanted = set(workflow.tested_co_ids(db, assessment.id))
    have = {m.co_id: m for m in question.co_mappings}
    for co_id, mapping in have.items():
        if co_id not in wanted:
            db.delete(mapping)
    for co_id in wanted - set(have):
        db.add(QuestionCOMapping(question_id=question.id, co_id=co_id, class_id=assessment.class_id))
    db.flush()
    db.refresh(question)


def run_and_persist_attainment(
    db: Session, user: User, *, assessment_id: UUID, marks_upload_id: UUID
) -> AttainmentCalculation:
    assessment = get_assessment(db, user, assessment_id)
    # Gate (T2.4, DEC-69): verified course policy, question paper and marks;
    # never the TEE (T4.1b)
    workflow.require_ready_to_generate(db, assessment)
    marks_upload = get_marks_upload(db, user, marks_upload_id)
    if marks_upload.assessment_id != assessment_id:
        raise OwnershipMismatchError(
            "This Marks Upload does not belong to the given Assessment."
        )

    questions = scored_questions(db, assessment)
    if not questions:
        raise CalculationFailureError("This Assessment has no persisted Questions to calculate against.")
    if workflow.is_marks_only(assessment):
        # No COs chosen: it tests all the course policy's COs (DEC-93)
        from services.assessment_service import set_default_cos
        set_default_cos(db, assessment)
        _sync_marks_only_cos(db, assessment, questions[0])

    engine_questions = engine_questions_of(db, assessment, questions)
    if not any(q.co_ids for q in engine_questions):
        raise CalculationFailureError("No question is tagged with a CO, so there is nothing to calculate.")

    cells = student_cells(db, marks_upload_id)
    if not cells:
        raise CalculationFailureError("This Marks Upload has no persisted marks for this Assessment.")
    # Only the leaves are scored (DEC-67): a whole-question column of an old upload is not
    scored_ids = {q.id for q in questions}
    if not any(qid in scored_ids for row in cells.values() for qid in row):
        raise CalculationFailureError(NOT_ON_THE_PAPER_MESSAGE)
    # The attempt rule per top-level question (engine v3, M2.3c): absent
    # students out, blanks inside an attempted question count as 0
    marks_by_question = engine.attempt_marks(engine_questions, list(cells.values()))

    results = engine.question_results(engine_questions, marks_by_question)
    co_percentages = engine.assessment_co_percentages(engine_questions, results)
    # Several sets (v4, M2.5b, DEC-112): each student with their own set's CO
    # tags; a student without a set (an upload before M2.5b) is in the primary
    question_co: list[dict] = []
    tags_by_set = set_tags(assessment, questions)
    if tags_by_set is not None:
        labels = student_set_labels(db, marks_upload_id)
        primary = primary_set_label(assessment)
        student_tags = [tags_by_set.get(labels.get(sid, primary), tags_by_set[primary]) for sid in cells]
        per_co = engine.set_co_results(engine_questions, marks_by_question, student_tags)
        co_by_code = {
            m.course_outcome.code: m.co_id for q in questions for m in q.co_mappings if m.course_outcome is not None
        }
        if any(code not in co_by_code for _, code in per_co):
            co_by_code.update({co.code: co.id for co in _policy_cos(db, assessment)})
        by_code = engine.set_co_percentages(engine_questions, per_co)
        co_percentages = {co_by_code[code]: pct for code, pct in by_code.items() if code in co_by_code}
        question_co = [
            {"question_id": str(qid), "co_id": str(co_by_code[code]), "co_code": code,
             "attempted": r.attempted, "attained": r.attained,
             "percentage": str(r.percentage) if r.percentage is not None else None}
            for (qid, code), r in per_co.items() if code in co_by_code
        ]
    if not co_percentages:
        raise CalculationFailureError(NOTHING_ATTEMPTED_MESSAGE)

    # Replace the existing calculation: old results and reports go in the same transaction
    old_calcs = list(db.scalars(select(AttainmentCalculation.id).where(AttainmentCalculation.assessment_id == assessment_id)))
    workflow.delete_results(db, [assessment_id])

    calculation = AttainmentCalculation(
        assessment_id=assessment_id,
        marks_upload_id=marks_upload_id,
        calculation_version=CALCULATION_VERSION,
        threshold=THRESHOLD_PCT,
        status="COMPLETED",
        input_snapshot={
            "warnings": [],
            "threshold": str(engine.ATTAINMENT_THRESHOLD),
            "untagged_question_ids": [str(q.id) for q in engine_questions if not q.co_ids],
            "not_attempted_question_ids": [str(r.question_id) for r in results if r.percentage is None],
            # Several sets (M2.5b): the per-(question, CO) results over each CO's own students
            **({"question_co": question_co} if question_co else {}),
        },
        completed_at=datetime.datetime.now(datetime.timezone.utc),
    )
    db.add(calculation)
    db.flush()

    for question, result in zip(engine_questions, results):
        for co_id in question.co_ids:
            db.add(QuestionAttainment(
                calculation_id=calculation.id,
                question_id=question.id,
                co_id=co_id,
                assessment_id=assessment_id,
                max_marks=result.max_marks,
                threshold_marks=result.threshold_marks,
                valid_student_count=result.attempted,
                students_above_threshold=result.attained,
                attainment_percentage=result.percentage,
            ))
    for co_id, percentage in co_percentages.items():
        db.add(COAttainment(
            calculation_id=calculation.id,
            co_id=co_id,
            assessment_id=assessment_id,
            class_id=assessment.class_id,
            attainment_percentage=percentage,
        ))

    db.flush()
    db.refresh(calculation)
    audit.record(
        db, user, "attainment.generate", assessment,
        before={"replaced_calculation_ids": old_calcs} if old_calcs else None,
        after={
            "calculation_id": calculation.id, "marks_upload_id": marks_upload_id,
            "calculation_version": CALCULATION_VERSION, "threshold": THRESHOLD_PCT,
            "course_outcomes": len(co_percentages), "questions": len(results),
        },
        summary=f"Generated attainment for {assessment.name} — {len(co_percentages)} COs",
    )
    return calculation


def get_attainment_calculation(
    db: Session, user: User, calculation_id: UUID
) -> AttainmentCalculation:
    calc = db.scalar(
        select(AttainmentCalculation)
        .where(AttainmentCalculation.id == calculation_id)
        .options(
            selectinload(AttainmentCalculation.question_attainments),
            selectinload(AttainmentCalculation.co_attainments),
        )
    )
    if calc is None or not access.can_access_assessment(db, user, calc.assessment_id):
        raise NotFoundError(f"Attainment calculation {calculation_id} not found.")
    return calc


def list_calculations_for_assessment(
    db: Session, user: User, assessment_id: UUID
) -> list[AttainmentCalculation]:
    get_assessment(db, user, assessment_id)
    return list(
        db.scalars(
            select(AttainmentCalculation)
            .where(AttainmentCalculation.assessment_id == assessment_id)
            .order_by(AttainmentCalculation.created_at.desc())
        )
    )


def delete_attainment_calculation(db: Session, user: User, calculation_id: UUID) -> None:
    calc = get_attainment_calculation(db, user, calculation_id)
    from models import Report
    from services.report_service import delete_report
    reports = list(db.scalars(select(Report).where(Report.calculation_id == calculation_id)))
    for r in reports:
        delete_report(db, user, r.id, _audit=False)
    assessment = get_assessment(db, user, calc.assessment_id)
    audit.record(
        db, user, "attainment.delete", assessment,
        before={"calculation_id": calc.id, "reports": len(reports)},
        summary=f"Deleted the attainment calculation of {assessment.name}",
    )
    db.delete(calc)
    db.flush()
