"""Attainment persistence — runs the existing, authoritative attainment
algorithm (modules/attainment/attainment_service.py) against PERSISTED
Questions/QuestionCOMapping/StudentMark rows instead of freshly-parsed
CP/QP/marks bytes, and persists the result.

This does NOT reimplement the algorithm. It reuses the exact same pure
functions the original pipeline uses (`_build_qp_question_lookup`,
`_extract_marks_by_question`, `_resolve_questions_against_marks`,
`_compute_question_attainment`, `_compute_co_attainment_from_questions`)
by first reshaping the persisted rows into the same plain-dict shapes
those functions already expect (a `qp_parsed`-like dict and a
`marks_result`-like dict), running them unmodified, and then translating
the results back into ORM rows. The 40% threshold, weighted-average CO
aggregation, and multi-CO fan-out behavior are exactly what
run_attainment() already computes — this is the single authoritative
implementation, not a second one.

Persisting a "parent_collapsed" resolution (see
_resolve_questions_against_marks — a marks column only had an aggregate
mark for e.g. "Q1" while the QP had separate Q1(a)/Q1(b) rows sharing
the same CO set) has no single corresponding Question row in the
database, since the collapse is a marks-matching compromise, not a real
QP structure. Such a result is persisted against the FIRST of its
`original_questions` as an anchor — valid because a parent-collapse only
ever happens when every grouped sub-question already shares the exact
same CO set (see QuestionCOMapping/course_policy.py), so any one of them
carries a legitimate (question_id, co_id) mapping for that group's COs.
The persisted max_marks/attainment_percentage are the true combined
values from the algorithm — nothing about the computed numbers is
altered by this anchoring choice.
"""

import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import (
    AttainmentCalculation,
    COAttainment,
    CourseOutcome,
    Question,
    QuestionAttainment,
    StudentMark,
    User,
)
from modules.attainment.attainment_service import (
    _build_qp_question_lookup,
    _compute_co_attainment_from_questions,
    _compute_question_attainment,
    _extract_marks_by_question,
    normalize_question_id,
    _resolve_questions_against_marks,
)
from services import access, audit, workflow
from services.assessment_service import get_assessment
from services.errors import CalculationFailureError, NotFoundError, OwnershipMismatchError
from services.marks_upload_service import get_marks_upload
from services.question_service import list_questions_for_assessment

CALCULATION_VERSION = "v1-threshold40"
THRESHOLD_PCT = 40


def run_and_persist_attainment(
    db: Session, user: User, *, assessment_id: UUID, marks_upload_id: UUID
) -> AttainmentCalculation:
    assessment = get_assessment(db, user, assessment_id)
    # Gate (T2.4, DEC-69): verified course policy, question paper and marks
    workflow.require_ready_to_generate(db, assessment)
    marks_upload = get_marks_upload(db, user, marks_upload_id)
    if marks_upload.assessment_id != assessment_id:
        raise OwnershipMismatchError(
            "This Marks Upload does not belong to the given Assessment."
        )

    questions = list_questions_for_assessment(db, user, assessment_id)
    if not questions:
        raise CalculationFailureError("This Assessment has no persisted Questions to calculate against.")

    question_by_norm_id = {normalize_question_id(q.question_no): q for q in questions}
    co_by_code: dict[str, CourseOutcome] = {}
    qp_questions = []
    # A question with sub-parts is scored through them (DEC-67): only the
    # leaves are questions to the engine (a marks column for the parent
    # still resolves as the engine's "parent_collapsed" case)
    parent_ids = {q.parent_question_id for q in questions if q.parent_question_id is not None}
    for q in questions:
        if q.id in parent_ids:
            continue
        co_ids = []
        for mapping in q.co_mappings:
            co_by_code[mapping.course_outcome.code] = mapping.course_outcome
            co_ids.append(mapping.course_outcome.code)
        qp_questions.append({"question_no": q.question_no, "marks": float(q.max_marks), "co_ids": co_ids})
    qp_parsed = {"questions": qp_questions}

    marks_rows = db.execute(
        select(Question.question_no, StudentMark.marks)
        .join(StudentMark, StudentMark.question_id == Question.id)
        .where(StudentMark.marks_upload_id == marks_upload_id)
    ).all()
    marks_by_question_no: dict[str, list] = {}
    for question_no, mark in marks_rows:
        marks_by_question_no.setdefault(question_no, []).append(
            float(mark) if mark is not None else None
        )
    marks_result = {
        "sheets": {
            "persisted": {
                "student_marks": [
                    {"question_id": question_no, "marks": marks}
                    for question_no, marks in marks_by_question_no.items()
                ]
            }
        }
    }

    qp_lookup = _build_qp_question_lookup(qp_parsed)
    if not qp_lookup:
        raise CalculationFailureError("No persisted Questions have both a CO mapping and marks > 0.")

    marks_lookup = _extract_marks_by_question(marks_result)
    if not marks_lookup:
        raise CalculationFailureError("This Marks Upload has no persisted marks for this Assessment.")

    resolved, warnings = _resolve_questions_against_marks(qp_lookup, marks_lookup)
    question_attainment = _compute_question_attainment(resolved)
    if not question_attainment:
        raise CalculationFailureError(
            "No Question IDs matched between the persisted Questions and this Marks Upload."
        )
    co_attainment = _compute_co_attainment_from_questions(question_attainment)

    # Replace existing calculation if one already exists for this assessment
    # (old calculation, results and reports deleted in the same transaction)
    from models import Report
    from services.report_service import _report_path
    from pathlib import Path

    old_reports = list(db.scalars(select(Report).where(Report.assessment_id == assessment_id)))
    for rep in old_reports:
        try:
            p = Path(_report_path(rep.id))
            if p.exists():
                p.unlink()
        except Exception:
            pass
        db.delete(rep)
    db.flush()

    old_calcs = list(db.scalars(select(AttainmentCalculation).where(AttainmentCalculation.assessment_id == assessment_id)))
    for c in old_calcs:
        db.delete(c)
    db.flush()

    calculation = AttainmentCalculation(
        assessment_id=assessment_id,
        marks_upload_id=marks_upload_id,
        calculation_version=CALCULATION_VERSION,
        threshold=THRESHOLD_PCT,
        status="COMPLETED",
        input_snapshot={"warnings": warnings},
        completed_at=datetime.datetime.now(datetime.timezone.utc),
    )
    db.add(calculation)
    db.flush()

    for qa in question_attainment:
        anchor_question_no = qa["original_questions"][0]
        anchor_question = question_by_norm_id.get(normalize_question_id(anchor_question_no))
        if anchor_question is None:
            continue
        for co_code in qa["co_ids"]:
            co_row = co_by_code.get(co_code)
            if co_row is None:
                continue
            db.add(QuestionAttainment(
                calculation_id=calculation.id,
                question_id=anchor_question.id,
                co_id=co_row.id,
                assessment_id=assessment_id,
                max_marks=qa["max_marks"],
                threshold_marks=qa["threshold_marks"],
                valid_student_count=qa["total_students"],
                students_above_threshold=qa["students_above_threshold"],
                attainment_percentage=qa["attainment_pct"],
            ))

    for coa in co_attainment:
        co_row = co_by_code.get(coa["co"])
        if co_row is None:
            continue
        db.add(COAttainment(
            calculation_id=calculation.id,
            co_id=co_row.id,
            assessment_id=assessment_id,
            class_id=assessment.class_id,
            attainment_percentage=coa["attainment_pct"],
        ))

    db.flush()
    db.refresh(calculation)
    audit.record(
        db, user, "attainment.generate", assessment,
        before={"replaced_calculation_ids": [c.id for c in old_calcs]} if old_calcs else None,
        after={
            "calculation_id": calculation.id, "marks_upload_id": marks_upload_id,
            "calculation_version": CALCULATION_VERSION, "threshold": THRESHOLD_PCT,
            "course_outcomes": len(co_attainment), "questions": len(question_attainment),
        },
        summary=f"Generated attainment for {assessment.name} — {len(co_attainment)} COs",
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
