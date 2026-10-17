"""Attainment calculation (Generate) — engine v2, the DLD template method
(T4.1, DEC-84–DEC-90). The formulas live in modules/attainment/engine.py as
pure functions; this module loads the verified rows, runs them and stores
the result:

  * one QuestionAttainment row per (leaf question, CO): attempted
    (`valid_student_count`), attained (`students_above_threshold`) and the
    question % (`attainment_percentage`, NULL when nobody attempted it);
  * one COAttainment row per CO that has a value: the assessment CO %.

Only leaf questions count (a question with sub-parts is scored through
them, DEC-67); a mark is a number, blank (not attempted) or AB (absent),
and only numbers are attempts. A marks-only assessment's single "Marks"
column counts for the COs tested on its card (all the CP's COs by default).

One calculation per assessment: Generate replaces the previous one with its
results and reports, in the same transaction (T0.4). Values are stored at
full precision; rounding is for display only.
"""

import datetime
from decimal import Decimal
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
    User,
)
from modules.attainment import engine
from services import access, audit, workflow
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
    """The questions marks are entered for, in paper order: the leaves (a
    legacy upload's whole-question total columns are not part of the
    paper), or a marks-only assessment's "Marks" row."""
    from services.marks_template_service import MARKS_ONLY_FLAG

    questions = list(db.scalars(
        select(Question).where(Question.assessment_id == assessment.id)
        .order_by(Question.display_order, Question.question_no)
        .options(selectinload(Question.co_mappings))
    ))
    if workflow.is_marks_only(assessment):
        return [q for q in questions if (q.raw_data or {}).get(MARKS_ONLY_FLAG)]
    parents = {q.parent_question_id for q in questions if q.parent_question_id is not None}
    return [q for q in questions if q.id not in parents and not (q.raw_data or {}).get("is_parent_total")]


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

    engine_questions = [
        engine.EngineQuestion(
            id=q.id, max_marks=Decimal(q.max_marks), co_ids=tuple(m.co_id for m in q.co_mappings),
        )
        for q in questions
    ]
    if not any(q.co_ids for q in engine_questions):
        raise CalculationFailureError("No question is tagged with a CO, so there is nothing to calculate.")

    rows = db.execute(
        select(StudentMark.question_id, StudentMark.marks)
        .where(StudentMark.marks_upload_id == marks_upload_id)
    ).all()
    if not rows:
        raise CalculationFailureError("This Marks Upload has no persisted marks for this Assessment.")
    # Only the leaves are scored (DEC-67): a whole-question column of an old upload is not
    if not any(question_id in {q.id for q in questions} for question_id, _ in rows):
        raise CalculationFailureError(NOT_ON_THE_PAPER_MESSAGE)
    marks_by_question: dict[UUID, list] = {}
    for question_id, mark in rows:
        # Blank (not attempted) and AB (absent) are both NULL: left out
        marks_by_question.setdefault(question_id, []).append(Decimal(mark) if mark is not None else None)

    results = engine.question_results(engine_questions, marks_by_question)
    co_percentages = engine.assessment_co_percentages(engine_questions, results)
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
