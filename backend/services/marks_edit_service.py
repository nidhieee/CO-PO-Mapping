"""Correcting marks in the app before they are verified (T3.4, DEC-83).

All four act on the assessment's latest marks upload, owner or admin only
(others 404), and only while the marks are not verified (409 "These marks
are verified and locked…"):

  * `edit_cells`      — a list of {student_id, question_id, value}; value is a
                        number 0..max, "AB" (absent) or None (blank = not
                        attempted), checked like the template. Every problem
                        is reported (422) and nothing is saved unless all pass.
  * `update_student`  — a student's roll no and name.
  * `add_student`     — a student missing from the sheet (SAP ID unique in the
                        class: an existing student of the class is reused),
                        with blank marks on every column.
  * `remove_student`  — that student's marks for this assessment only (the
                        student stays in the class).

Audited as marks.edit / marks.student_add / marks.student_remove with counts
and ids only: never a mark, a name or a SAP ID (DEC-43). After a change the
upload's import warnings are worked out again (T4.1), so a fixed problem no
longer shows. Every service flushes only; the route commits.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, MarksUpload, Question, Student, StudentMark, User
from modules.marks.marks_template import number_text
from services import audit, marks_review_service, workflow
from services.assessment_service import get_assessment
from services.errors import ConflictError, InvalidInputError, NotFoundError
from services.marks_template_service import _label, _mark, _marks_only_question, _paper, refresh_import_warnings

NO_MARKS_MESSAGE = "Upload the marks first."


def _editable(db: Session, user: User, assessment_id: UUID) -> tuple[Assessment, MarksUpload]:
    assessment = get_assessment(db, user, assessment_id)
    marks_review_service.require_marks_unlocked(assessment)
    upload = marks_review_service.latest_upload(db, assessment.id)
    if upload is None:
        raise ConflictError(NO_MARKS_MESSAGE)
    return assessment, upload


def _students_in_upload(db: Session, upload_id: UUID) -> set[UUID]:
    return set(db.scalars(select(StudentMark.student_id).where(StudentMark.marks_upload_id == upload_id).distinct()))


def _student_label(student: Student) -> str:
    return f"SAP {student.sap_id}" if student.sap_id else student.student_identifier


def _scorable_questions(db: Session, assessment: Assessment) -> dict[UUID, Question]:
    """The questions a mark can be entered for: the paper's leaves (or the
    marks-only "Marks" row)."""
    if workflow.is_marks_only(assessment):
        q = _marks_only_question(db, assessment.id)
        return {q.id: q} if q else {}
    questions = list(db.scalars(select(Question).where(Question.assessment_id == assessment.id)))
    parents = {q.parent_question_id for q in questions if q.parent_question_id}
    return {q.id: q for q in questions if q.id not in parents}


def _grid_question_ids(db: Session, assessment: Assessment, upload: MarksUpload) -> list[UUID]:
    """The columns of the marks: those the upload has, else the paper's."""
    ids = list(db.scalars(
        select(StudentMark.question_id).where(StudentMark.marks_upload_id == upload.id).distinct()
    ))
    if ids:
        return ids
    if workflow.is_marks_only(assessment):
        q = _marks_only_question(db, assessment.id)
        return [q.id] if q else []
    return [q.id for q in _paper(db, assessment).questions]


# ── Cells ───────────────────────────────────────────────────────────────────

def edit_cells(db: Session, user: User, assessment_id: UUID, cells: list[dict]) -> Assessment:
    assessment, upload = _editable(db, user, assessment_id)
    if not cells:
        return assessment
    in_upload = _students_in_upload(db, upload.id)
    students = {s.id: s for s in db.scalars(
        select(Student).where(Student.id.in_({c["student_id"] for c in cells}), Student.class_id == assessment.class_id)
    )}
    questions = _scorable_questions(db, assessment)

    errors: list[dict] = []
    planned: list[tuple[Student, Question, object, bool]] = []
    seen: set[tuple[UUID, UUID]] = set()
    for cell in cells:
        sid, qid = cell["student_id"], cell["question_id"]
        student, question = students.get(sid), questions.get(qid)
        ref = {"student_id": sid, "question_id": qid}
        if student is None or sid not in in_upload:
            errors.append({**ref, "message": "This student is not in these marks."})
            continue
        if question is None:
            errors.append({**ref, "message": f"{_student_label(student)}: this question takes no marks here."})
            continue
        where = f"{_student_label(student)} · {_label(question.question_no)}"
        if (sid, qid) in seen:
            errors.append({**ref, "message": f"{where}: listed twice."})
            continue
        seen.add((sid, qid))
        value = cell.get("value")
        kind, parsed = _mark(value) if not isinstance(value, bool) else ("bad", str(value))
        mx = question.max_marks
        if kind == "bad":
            errors.append({**ref, "message": f"{where}: \"{parsed}\" is not a mark. Enter a number, AB or leave it blank."})
        elif kind == "number" and parsed < 0:
            errors.append({**ref, "message": f"{where}: {number_text(parsed)} is less than 0."})
        elif kind == "number" and parsed > mx:
            errors.append({**ref, "message": f"{where}: {number_text(parsed)} is more than {number_text(mx)}."})
        else:
            planned.append((student, question, parsed if kind == "number" else None, kind == "absent"))
    if errors:
        count = len(errors)
        raise InvalidInputError(
            errors[0]["message"] if count == 1 else f"{count} marks could not be saved. Nothing was changed.",
            details={"errors": errors},
        )

    existing = {
        (m.student_id, m.question_id): m
        for m in db.scalars(select(StudentMark).where(
            StudentMark.marks_upload_id == upload.id,
            StudentMark.student_id.in_({s.id for s, _, _, _ in planned}),
        ))
    }
    changed = 0
    for student, question, value, absent in planned:
        row = existing.get((student.id, question.id))
        if row is None:
            db.add(StudentMark(
                marks_upload_id=upload.id, student_id=student.id, question_id=question.id,
                assessment_id=assessment.id, class_id=assessment.class_id, marks=value, absent=absent,
            ))
            changed += 1
        elif (row.marks is None) != (value is None) or (value is not None and row.marks != value) or row.absent != absent:
            row.marks, row.absent = value, absent
            changed += 1
    db.flush()
    if changed:
        refresh_import_warnings(db, assessment, upload)
        student_count = len({s.id for s, _, _, _ in planned})
        audit.record(
            db, user, "marks.edit", assessment,
            after={"marks_upload_id": upload.id, "cells": changed, "students": student_count},
            summary=f"Corrected {changed} mark{'s' if changed != 1 else ''} of {student_count} "
                    f"student{'s' if student_count != 1 else ''} in {assessment.name}",
        )
    return assessment


# ── Students ────────────────────────────────────────────────────────────────

def _student_in_marks(db: Session, assessment: Assessment, upload: MarksUpload, student_id: UUID) -> Student:
    student = db.get(Student, student_id)
    if student is None or student.class_id != assessment.class_id or student_id not in _students_in_upload(db, upload.id):
        raise NotFoundError(f"Student {student_id} is not in these marks.")
    return student


def _labels(assessment: Assessment) -> list[str]:
    from modules.qp.qp_sets import set_labels

    return set_labels(assessment.qp_sets)


def _set_student_set(db: Session, assessment: Assessment, upload: MarksUpload, student: Student, label) -> bool:
    """Writes the student's set (M2.5b); 422 for a label that is not a set of
    the paper. Returns True when it changed."""
    from models import StudentMarkSet

    labels = _labels(assessment)
    label = (label or "").strip().upper()
    if label not in labels:
        raise InvalidInputError(
            f"Choose the student's set: {', '.join(labels)}." if labels else "This paper has one set.",
            details={"field": "set_label"},
        )
    row = db.scalar(select(StudentMarkSet).where(
        StudentMarkSet.marks_upload_id == upload.id, StudentMarkSet.student_id == student.id,
    ))
    if row is not None and row.set_label == label:
        return False
    if row is None:
        db.add(StudentMarkSet(marks_upload_id=upload.id, student_id=student.id, assessment_id=assessment.id,
                              class_id=assessment.class_id, set_label=label))
    else:
        row.set_label = label
    return True


def update_student(db: Session, user: User, assessment_id: UUID, student_id: UUID, fields: dict) -> Student:
    assessment, upload = _editable(db, user, assessment_id)
    student = _student_in_marks(db, assessment, upload, student_id)
    changed = []
    if "roll_no" in fields:
        roll = (fields["roll_no"] or "").strip() or None
        if roll != student.roll_no:
            student.roll_no = roll
            changed.append("roll_no")
    if "name" in fields and fields["name"] is not None:
        name = fields["name"].strip()
        if name != student.name:
            student.name = name
            changed.append("name")
    # The set the student wrote (M2.5b): which set's COs score them
    if fields.get("set_label") is not None and _set_student_set(db, assessment, upload, student, fields["set_label"]):
        changed.append("set")
    db.flush()
    if changed:
        refresh_import_warnings(db, assessment, upload)
        label = {"roll_no": "roll no", "set": "set"}
        audit.record(
            db, user, "marks.edit", assessment,
            after={"marks_upload_id": upload.id, "student_id": student.id, "fields": changed},
            summary=f"Corrected a student's {' and '.join(label.get(f, f) for f in changed)} "
                    f"in the marks of {assessment.name}",
        )
    return student


def add_student(db: Session, user: User, assessment_id: UUID, data: dict) -> Student:
    assessment, upload = _editable(db, user, assessment_id)
    sap = (data.get("sap_id") or "").strip()
    if not sap.isdigit():
        raise InvalidInputError("The SAP ID can only contain digits.", details={"field": "sap_id"})
    name = (data.get("name") or "").strip()
    roll = (data.get("roll_no") or "").strip() or None

    student = db.scalar(select(Student).where(Student.class_id == assessment.class_id, Student.sap_id == sap))
    if student is None:
        student = db.scalar(select(Student).where(
            Student.class_id == assessment.class_id, Student.sap_id.is_(None), Student.student_identifier == sap,
        ))
    new_student = student is None
    if student is not None and student.id in _students_in_upload(db, upload.id):
        raise ConflictError(f"SAP ID {sap} is already in these marks.", details={"field": "sap_id"})
    if student is None:
        student = Student(class_id=assessment.class_id, student_identifier=sap, sap_id=sap, roll_no=roll, name=name)
        db.add(student)
    else:
        student.sap_id = student.sap_id or sap
        if roll:
            student.roll_no = roll
        if name:
            student.name = name
    db.flush()

    question_ids = _grid_question_ids(db, assessment, upload)
    if not question_ids:
        raise ConflictError("This assessment has no question to enter marks for.")
    if _labels(assessment):
        # Several sets: the set is part of the student's row (M2.5b)
        _set_student_set(db, assessment, upload, student, data.get("set_label"))
    for qid in question_ids:
        db.add(StudentMark(
            marks_upload_id=upload.id, student_id=student.id, question_id=qid,
            assessment_id=assessment.id, class_id=assessment.class_id, marks=None, absent=False,
        ))
    db.flush()
    from services.class_service import sync_class_strength_from_marks
    sync_class_strength_from_marks(db, assessment.class_id)
    refresh_import_warnings(db, assessment, upload)
    audit.record(
        db, user, "marks.student_add", assessment,
        after={"marks_upload_id": upload.id, "student_id": student.id, "new_student": new_student,
               "cells": len(question_ids)},
        summary=f"Added a student to the marks of {assessment.name}",
    )
    return student


def remove_student(db: Session, user: User, assessment_id: UUID, student_id: UUID) -> int:
    assessment, upload = _editable(db, user, assessment_id)
    student = _student_in_marks(db, assessment, upload, student_id)
    rows = list(db.scalars(select(StudentMark).where(
        StudentMark.marks_upload_id == upload.id, StudentMark.student_id == student.id,
    )))
    for row in rows:
        db.delete(row)
    from models import StudentMarkSet

    for row in db.scalars(select(StudentMarkSet).where(
        StudentMarkSet.marks_upload_id == upload.id, StudentMarkSet.student_id == student.id,
    )):
        db.delete(row)
    db.flush()
    from services.class_service import sync_class_strength_from_marks
    sync_class_strength_from_marks(db, assessment.class_id)
    refresh_import_warnings(db, assessment, upload)
    audit.record(
        db, user, "marks.student_remove", assessment,
        before={"marks_upload_id": upload.id, "student_id": student.id, "cells": len(rows)},
        summary=f"Removed a student from the marks of {assessment.name} — {len(rows)} marks",
    )
    return len(rows)

