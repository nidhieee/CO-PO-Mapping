"""Marks Upload persistence — integrates the existing marks pipeline
(modules/marks/marks_service.process_marks) with the database.

Pipeline (unchanged): workbook bytes -> extract_marks_sheet -> parse_marks
-> validate_marks -> per-question averages. This module only adds
persistence, using the additive `students` field described in
marks_service.py's OUTPUT CONTRACT (row-indexed identifier/name, added
in this same phase specifically so real Student rows can be created).

Immutability: there is no update path here by design — a MarksUpload and
its StudentMark rows are written once, in one transaction, at upload
time. Correcting a mistake is `delete_marks_upload` (which CASCADEs its
own StudentMark rows only — see models/marks.py) followed by a fresh
upload call. No route in this API exposes editing an individual mark.

Question matching is a literal, exact match between a marks column's
normalized id and a persisted Question's normalized `question_no` — it
deliberately does NOT use the "parent aggregate column" collapsing
heuristic that modules/attainment/attainment_service.py applies at
*calculation* time. What gets stored here is exactly what the workbook
says, column-for-column; reconciling an aggregate-only column against
several sub-question COs is an attainment-computation concern, not a
storage one, and reusing that exact same reconciliation logic at
calculation time (see attainment_calc_service.py) is what keeps this a
single authoritative algorithm rather than two.

NULL vs zero: `marks_result["sheets"][...]["student_marks"][i]["marks"]`
already distinguishes them (see modules/marks/marks_parser._safe_float);
this module copies that value into StudentMark.marks unchanged — a
missing mark stays NULL, a zero stays 0.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from models import Document, MarksUpload, Question, Student, StudentMark
from modules.attainment.attainment_service import _normalize_question_id
from modules.marks.marks_service import process_marks
from services.assessment_service import get_assessment
from services.errors import ConflictError, NotFoundError, ParsingFailureError
from services.file_utils import guess_mime_type, sha256_hex
from services.question_service import list_questions_for_assessment


def _get_or_create_student(
    db: Session, *, class_id: UUID, identifier: str, name: str, cache: dict
) -> Student:
    if identifier in cache:
        return cache[identifier]
    student = db.scalar(
        select(Student).where(Student.class_id == class_id, Student.student_identifier == identifier)
    )
    if student is None:
        student = Student(class_id=class_id, student_identifier=identifier, name=name or identifier)
        db.add(student)
        db.flush()
    cache[identifier] = student
    return student


def process_and_persist_marks_upload(
    db: Session, *, assessment_id: UUID, content: bytes, filename: str
) -> tuple[MarksUpload, dict]:
    assessment = get_assessment(db, assessment_id)

    marks_result = process_marks(content, filename)
    if marks_result.get("status") != "success":
        raise ParsingFailureError(marks_result.get("message") or "Failed to parse marks workbook.")

    sheets = marks_result.get("sheets") or {}
    if not sheets:
        raise ParsingFailureError("No sheets found in the uploaded workbook.")

    # Every sheet with any question columns must have a recognizable
    # per-student identifier column — persisting marks with no way to
    # attribute them to a real Student would mean either fabricating an
    # identity or silently discarding the marks; do neither.
    missing_identity_sheets = [
        name for name, sheet in sheets.items()
        if sheet.get("questions") and any(s.get("identifier") is None for s in sheet.get("students", []))
    ]
    if missing_identity_sheets:
        raise ParsingFailureError(
            "Could not find a student-identifier column (e.g. 'SAP ID', 'Roll No') "
            f"in sheet(s): {', '.join(missing_identity_sheets)}. Marks cannot be "
            "attributed to students without one."
        )

    persisted_questions = list_questions_for_assessment(db, assessment_id)
    question_by_norm_id = {_normalize_question_id(q.question_no): q for q in persisted_questions}

    document = Document(
        class_id=assessment.class_id,
        document_type="MARKS",
        file_name=filename,
        mime_type=guess_mime_type(filename),
        file_size=len(content),
        sha256_hash=sha256_hex(content),
    )
    db.add(document)
    db.flush()

    all_valid = all(sheet.get("validation", {}).get("valid", True) for sheet in sheets.values())
    marks_upload = MarksUpload(
        assessment_id=assessment_id,
        class_id=assessment.class_id,
        document_id=document.id,
        status="VALIDATED" if all_valid else "NEEDS_REVIEW",
        validation_result={name: sheet.get("validation") for name, sheet in sheets.items()},
    )
    db.add(marks_upload)
    db.flush()

    student_cache: dict[str, Student] = {}
    unmatched_columns: list[str] = []
    persisted_mark_count = 0

    for sheet_name, sheet in sheets.items():
        students_by_row = {s["row_index"]: s for s in sheet.get("students", [])}

        for entry in sheet.get("student_marks", []):
            norm_id = _normalize_question_id(entry.get("question_id", ""))
            question = question_by_norm_id.get(norm_id)
            if question is None:
                unmatched_columns.append(f"{sheet_name}: {entry.get('question_id')}")
                continue

            for row_idx, mark_value in enumerate(entry.get("marks", [])):
                student_info = students_by_row.get(row_idx)
                if student_info is None or not student_info.get("identifier"):
                    continue
                student = _get_or_create_student(
                    db, class_id=assessment.class_id,
                    identifier=student_info["identifier"], name=student_info.get("name"),
                    cache=student_cache,
                )
                db.add(StudentMark(
                    marks_upload_id=marks_upload.id,
                    student_id=student.id,
                    question_id=question.id,
                    assessment_id=assessment_id,
                    class_id=assessment.class_id,
                    marks=mark_value,
                ))
                persisted_mark_count += 1

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Duplicate student/question mark detected in the upload.") from exc

    validation = {
        "sheets": {name: sheet.get("validation") for name, sheet in sheets.items()},
        "students_matched": len(student_cache),
        "marks_persisted": persisted_mark_count,
        "unmatched_question_columns": unmatched_columns,
    }
    return marks_upload, validation


def get_marks_upload(db: Session, marks_upload_id: UUID) -> MarksUpload:
    upload = db.get(MarksUpload, marks_upload_id)
    if upload is None:
        raise NotFoundError(f"Marks upload {marks_upload_id} not found.")
    return upload


def list_marks_uploads_for_assessment(db: Session, assessment_id: UUID) -> list[MarksUpload]:
    get_assessment(db, assessment_id)
    return list(
        db.scalars(
            select(MarksUpload)
            .where(MarksUpload.assessment_id == assessment_id)
            .order_by(MarksUpload.uploaded_at.desc())
        )
    )


def count_students_for_upload(db: Session, marks_upload_id: UUID) -> int:
    student_ids = db.scalars(
        select(StudentMark.student_id)
        .where(StudentMark.marks_upload_id == marks_upload_id)
        .distinct()
    )
    return len(list(student_ids))


def delete_marks_upload(db: Session, marks_upload_id: UUID) -> None:
    """The replacement workflow: delete this upload (CASCADEs its own
    StudentMark rows only), then call process_and_persist_marks_upload
    again with the corrected file."""
    upload = get_marks_upload(db, marks_upload_id)
    db.delete(upload)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Cannot delete this marks upload while an Attainment "
            "Calculation still references it. Remove the calculation first."
        ) from exc
