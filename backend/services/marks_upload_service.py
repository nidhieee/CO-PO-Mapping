"""Marks Upload persistence — integrates the existing marks pipeline
(modules/marks/marks_service.process_marks) with the database.

LEGACY (T3.2, DEC-82): no route uses `process_and_persist_marks_upload`
any more. Marks come in only through the AttainX template
(services/marks_template_service.py); the heuristic parser is kept as an
internal function (e.g. a future "convert a legacy sheet" helper). The
shared helpers below (replace impact, wipe, list, delete) are still used.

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

import concurrent.futures
from uuid import UUID

from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

import config
from models import Document, MarksUpload, Question, Student, StudentMark, StudentMarkSet, User
from modules.attainment.attainment_service import _get_parent_question_id
from modules.marks.marks_normalizer import normalize_question_id
from modules.marks.marks_service import process_marks
from services import access, audit, marks_review_service, workflow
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
    # B-10: Blank names stay empty, never literal text "nan"
    clean_name = "" if (not name or str(name).strip().lower() in ("nan", "none")) else str(name).strip()
    if student is None:
        student = Student(class_id=class_id, student_identifier=identifier, name=clean_name or identifier)
        db.add(student)
        db.flush()
    elif clean_name and (student.name == student.student_identifier or not student.name or student.name.lower() in ("nan", "none")):
        student.name = clean_name
        db.flush()
    cache[identifier] = student
    return student


def process_and_persist_marks_upload(
    db: Session,
    user: User,
    *,
    assessment_id: UUID,
    content: bytes,
    filename: str,
    replace: bool = False,
) -> tuple[MarksUpload, dict]:
    """Internal / legacy: the heuristic parser path. Not used by any route."""
    assessment = get_assessment(db, user, assessment_id)
    # Verified marks are locked; marks need a verified question paper (or,
    # for a marks-only assessment, a verified course policy) — T2.4
    marks_review_service.require_marks_unlocked(assessment)
    workflow.require_marks_upload_allowed(db, assessment)

    existing_upload_count = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.assessment_id == assessment_id)
    ) or 0
    if existing_upload_count > 0 and not replace:
        raise ConflictError(
            "This assessment already has a marks upload. Replace it instead."
        )

    timeout_seconds = config.get_marks_parse_timeout_seconds()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(process_marks, content, filename)
        try:
            marks_result = future.result(timeout=timeout_seconds)
        except concurrent.futures.TimeoutError:
            raise ParsingFailureError(
                f"Marks parsing timed out after {timeout_seconds} seconds. Check the workbook and try again."
            )
    if marks_result.get("status") != "success":
        raise ParsingFailureError(marks_result.get("message") or "Failed to parse marks workbook.")

    sheets = marks_result.get("sheets") or {}
    if not sheets:
        raise ParsingFailureError("No sheets found in the uploaded workbook.")

    # B-02: Check for missing identity. Reject ONLY rows that have marks but no student ID.
    # Sheets that have question columns but no students and no skipped rows at all lack an ID column.
    for sheet_name, sheet in sheets.items():
        if sheet.get("questions") and not sheet.get("students") and not sheet.get("skipped_rows"):
            raise ParsingFailureError(
                "Could not find a student-identifier column (e.g. 'SAP ID', 'Roll No') "
                f"in sheet '{sheet_name}'. Marks cannot be attributed to students without one."
            )
        for invalid_row in sheet.get("rows_with_marks_no_id", []):
            raise ParsingFailureError(f"Row {invalid_row['excel_row']} has marks but no student ID")

    persisted_questions = list_questions_for_assessment(db, user, assessment_id)
    question_by_norm_id = {normalize_question_id(q.question_no): q for q in persisted_questions}

    # B-02: Check "Max Marks" row values against questions' max_marks and warn on mismatch
    max_marks_warnings: list[str] = []
    for sheet_name, sheet in sheets.items():
        mm_row = sheet.get("max_marks_row")
        if mm_row:
            sheet_max_vals = mm_row.get("values", {})
            for raw_qid, sheet_max in sheet_max_vals.items():
                if sheet_max is not None:
                    norm_id = normalize_question_id(raw_qid)
                    q = question_by_norm_id.get(norm_id)
                    if q is not None and float(q.max_marks) != float(sheet_max):
                        w = f"Max marks mismatch for {q.question_no}: sheet has {sheet_max}, expected {q.max_marks}"
                        max_marks_warnings.append(w)
                        sheet.setdefault("validation", {}).setdefault("warnings", []).append(w)

    # B-06 & B-09 validation pass across all sheets
    # Ensure whole-question parent columns exist in the database or are matched
    range_errors: list[str] = []
    unmatched_columns: list[str] = []

    for sheet_name, sheet in sheets.items():
        students_by_row = {s["row_index"]: s for s in sheet.get("students", [])}

        for entry in sheet.get("student_marks", []):
            norm_id = normalize_question_id(entry.get("question_id", ""))
            question = question_by_norm_id.get(norm_id)

            # B-06: A marks column for a whole question (e.g. "Q1" when paper has Q1(a), Q1(b))
            # Store it so attainment calculation can use it as parent total fallback
            max_m: float | None = None
            q_label: str = ""
            if question is not None:
                max_m = float(question.max_marks)
                q_label = question.question_no
            else:
                matching_children = [
                    q for q in persisted_questions
                    if normalize_question_id(_get_parent_question_id(q.question_no)) == norm_id
                ]
                if matching_children:
                    parent_max = sum(float(c.max_marks) for c in matching_children)
                    max_m = parent_max
                    q_label = entry.get("question_id") or f"Q{norm_id}"

            if max_m is None:
                unmatched_columns.append(f"{sheet_name}: {entry.get('question_id')}")
                continue

            # B-09: Validate 0 <= mark <= max_m
            col_idx = entry.get("col_index")
            col_letter = get_column_letter(col_idx + 1) if col_idx is not None else "?"
            max_str = f"{int(max_m)}" if max_m.is_integer() else f"{max_m}"

            for row_idx, mark_value in enumerate(entry.get("marks", [])):
                if mark_value is None:
                    continue
                student_info = students_by_row.get(row_idx)
                excel_row = student_info.get("excel_row", row_idx + 1) if student_info else (row_idx + 1)
                cell_ref = f"{col_letter}{excel_row}"
                mark_str = f"{int(mark_value)}" if float(mark_value).is_integer() else f"{mark_value}"

                if mark_value < 0:
                    range_errors.append(f"{cell_ref}: {mark_str} is below 0 for {q_label}")
                elif mark_value > max_m:
                    range_errors.append(f"{cell_ref}: {mark_str} is above max {max_str} for {q_label}")

    # B-09: If any out-of-range marks exist, collect ALL errors and reject
    if range_errors:
        raise ParsingFailureError("; ".join(range_errors))

    # On validation success, if replace=True, wipe previous marks uploads and calculations/reports
    if replace and existing_upload_count > 0:
        marks_deleted = get_replace_impact(db, user, assessment_id)
        _wipe_assessment_marks_and_dependents(db, assessment_id)
        persisted_questions = list_questions_for_assessment(db, user, assessment_id)
        question_by_norm_id = {normalize_question_id(q.question_no): q for q in persisted_questions}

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

    # Kept with the upload for the review's summary: a count, no row content
    for sheet in sheets.values():
        sheet.setdefault("validation", {})["skipped_row_count"] = len(sheet.get("skipped_rows") or [])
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
    persisted_mark_count = 0
    replacing = existing_upload_count > 0

    for sheet_name, sheet in sheets.items():
        students_by_row = {s["row_index"]: s for s in sheet.get("students", [])}

        for entry in sheet.get("student_marks", []):
            norm_id = normalize_question_id(entry.get("question_id", ""))
            question = question_by_norm_id.get(norm_id)
            if question is None:
                # B-06: Create parent question on the fly if it matches children
                matching_children = [
                    q for q in persisted_questions
                    if normalize_question_id(_get_parent_question_id(q.question_no)) == norm_id
                ]
                if matching_children:
                    parent_q = Question(
                        assessment_id=assessment_id,
                        class_id=assessment.class_id,
                        question_no=entry.get("question_id") or f"Q{norm_id}",
                        max_marks=sum(c.max_marks for c in matching_children),
                        display_order=min(
                            (c.display_order for c in matching_children if c.display_order is not None),
                            default=0,
                        ),
                        raw_data={"is_parent_total": True, "child_questions": [c.question_no for c in matching_children]},
                    )
                    db.add(parent_q)
                    db.flush()
                    question = parent_q
                    question_by_norm_id[norm_id] = parent_q

            if question is None:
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

    # New or replaced marks have not been verified by anyone yet (T2.4)
    marks_review_service.reset_marks_review(assessment)
    db.flush()
    from services.class_service import sync_class_strength_from_marks
    sync_class_strength_from_marks(db, assessment.class_id)

    # Counts only: never the marks themselves, never a student's name or id
    saved = f"{len(student_cache)} students, {persisted_mark_count} marks"
    if replacing:
        taken = audit.counts_text(marks_deleted, _MARKS_DELETED_LABELS)
        summary = f"Replaced marks ({saved})" + (f" — deleted {taken}" if taken else "")
    else:
        summary = f"Uploaded marks — {saved}"
    audit.record(
        db, user, "marks.replace" if replacing else "marks.upload", assessment,
        before={"deleted": marks_deleted} if replacing else None,
        after={
            "marks_upload_id": marks_upload.id, "file_name": filename,
            "students": len(student_cache), "marks": persisted_mark_count,
            "status": marks_upload.status,
        },
        summary=summary,
    )

    validation = {
        "sheets": {name: sheet.get("validation") for name, sheet in sheets.items()},
        "students_matched": len(student_cache),
        "marks_persisted": persisted_mark_count,
        "unmatched_question_columns": unmatched_columns,
        "skipped_rows": [item for s in sheets.values() for item in s.get("skipped_rows", [])],
        "max_marks_warnings": max_marks_warnings,
    }
    return marks_upload, validation


_MARKS_DELETED_LABELS = {
    "marks_uploads": "marks uploads", "student_marks": "student marks",
    "calculations": "calculations", "reports": "reports",
}


def get_marks_upload(db: Session, user: User, marks_upload_id: UUID) -> MarksUpload:
    upload = db.get(MarksUpload, marks_upload_id)
    if upload is None or not access.can_access_class(db, user, upload.class_id):
        raise NotFoundError(f"Marks upload {marks_upload_id} not found.")
    return upload


def list_marks_uploads_for_assessment(
    db: Session, user: User, assessment_id: UUID
) -> list[MarksUpload]:
    get_assessment(db, user, assessment_id)
    return list(
        db.scalars(
            select(MarksUpload)
            .where(MarksUpload.assessment_id == assessment_id)
            .order_by(MarksUpload.uploaded_at.desc())
        )
    )


def count_students_for_upload(db: Session, marks_upload_id: UUID) -> int:
    """For an upload the caller already fetched for the acting user."""
    return db.scalar(
        select(func.count(func.distinct(StudentMark.student_id)))
        .where(StudentMark.marks_upload_id == marks_upload_id)
    ) or 0


def get_replace_impact(db: Session, user: User, assessment_id: UUID) -> dict[str, int]:
    """Returns counts of all marks uploads, student marks, calculations, and reports that
    would be deleted if this assessment's marks are replaced."""
    from models import AttainmentCalculation, Report

    get_assessment(db, user, assessment_id)

    marks_uploads = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.assessment_id == assessment_id)
    ) or 0

    student_marks = db.scalar(
        select(func.count(StudentMark.id)).where(StudentMark.assessment_id == assessment_id)
    ) or 0

    calculations = db.scalar(
        select(func.count(AttainmentCalculation.id)).where(AttainmentCalculation.assessment_id == assessment_id)
    ) or 0

    reports = db.scalar(
        select(func.count(Report.id)).where(Report.assessment_id == assessment_id)
    ) or 0

    return {
        "marks_uploads": marks_uploads,
        "student_marks": student_marks,
        "calculations": calculations,
        "reports": reports,
    }


def _wipe_assessment_marks_and_dependents(db: Session, assessment_id: UUID) -> None:
    """Wipes an assessment's reports (rows + files), calculations, marks uploads,
    and student marks in a single transaction. Does NOT delete students or questions."""
    from pathlib import Path
    from models import AttainmentCalculation, Report
    from services.report_service import _report_path

    # 1. Reports and physical report files
    reports = list(db.scalars(select(Report).where(Report.assessment_id == assessment_id)))
    for rep in reports:
        try:
            p = Path(_report_path(rep.id))
            if p.exists():
                p.unlink()
        except Exception:
            pass
        db.delete(rep)
    db.flush()

    # 2. Attainment calculations
    calcs = list(db.scalars(select(AttainmentCalculation).where(AttainmentCalculation.assessment_id == assessment_id)))
    for c in calcs:
        db.delete(c)
    db.flush()

    # 3. Marks uploads and student marks
    marks_uploads = list(db.scalars(select(MarksUpload).where(MarksUpload.assessment_id == assessment_id)))
    for mu in marks_uploads:
        db.delete(mu)
    db.flush()

    for sm in list(db.scalars(select(StudentMark).where(StudentMark.assessment_id == assessment_id))):
        db.delete(sm)
    # Each student's set (M2.5b); the foreign keys cascade too, this keeps the session in step
    for chosen in list(db.scalars(select(StudentMarkSet).where(StudentMarkSet.assessment_id == assessment_id))):
        db.delete(chosen)
    db.flush()

    # 4. Any synthetic parent questions created by previous marks uploads (B-06)
    from models import Question
    parent_qs = list(
        db.scalars(
            select(Question).where(
                Question.assessment_id == assessment_id,
                Question.raw_data["is_parent_total"].astext == "true",
            )
        )
    )
    for pq in parent_qs:
        db.delete(pq)
    db.flush()


def delete_marks_upload(db: Session, user: User, marks_upload_id: UUID) -> None:
    """The replacement workflow: delete this upload (CASCADEs its own
    StudentMark rows only), then call process_and_persist_marks_upload
    again with the corrected file."""
    upload = get_marks_upload(db, user, marks_upload_id)
    assessment = get_assessment(db, user, upload.assessment_id)
    marks_review_service.require_marks_unlocked(assessment)
    marks_review_service.reset_marks_review(assessment)
    mark_count = db.scalar(
        select(func.count(StudentMark.id)).where(StudentMark.marks_upload_id == marks_upload_id)
    ) or 0
    audit.record(
        db, user, "marks.delete", assessment,
        before={"marks_upload_id": upload.id, "student_marks": mark_count},
        summary=f"Deleted the marks of {assessment.name} — {mark_count} student marks",
    )
    db.delete(upload)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "Cannot delete this marks upload while an Attainment "
            "Calculation still references it. Remove the calculation first."
        ) from exc
    from services.class_service import sync_class_strength_from_marks
    sync_class_strength_from_marks(db, assessment.class_id)

