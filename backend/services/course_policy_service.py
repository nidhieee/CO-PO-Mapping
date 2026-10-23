"""Course Policy persistence — integrates the existing CP extraction
pipeline (modules/cp/cp_service.process_cp) with the database.

Pipeline (unchanged): PDF bytes -> extract_cp -> parse_cp_ai -> validate_cp
This module only adds the next step: persist the resulting structured
data as normalized rows so it can be fetched later without re-running
extraction.

academic_year vs academic_year_from_document: `course_policies.academic_year`
is set to the OWNING CLASS's academic_year (the database enforces this
must match via a composite foreign key — see models/course_policy.py).
Whatever the AI extraction itself read off the PDF's cover page is kept
separately, unconstrained, in `academic_year_from_document` — it is
extracted-document metadata and may legitimately disagree (misprint, OCR
error) with the authoritative Class year.
"""

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from models import (
    Assessment,
    AttainmentCalculation,
    COAttainment,
    COPOMapping,
    Class,
    Course,
    CourseOutcome,
    CoursePolicy,
    Document,
    MarksUpload,
    ProgramOutcome,
    ProgramSpecificOutcome,
    Question,
    QuestionAttainment,
    QuestionCOMapping,
    Report,
    Student,
    StudentMark,
    User,
)
from models.course_policy import REVIEW_APPROVED, REVIEW_DRAFT
from modules.cp.assessment_co_map import build_assessment_co_map
from modules.cp.assessment_scheme import (
    TERM_END_TYPE, _parse_marks, build_assessment_components, is_aggregate, is_term_end, map_assessment_type,
)
from modules.cp.cp_service import process_cp
from services import access, assessment_service, audit, llm_health, provenance, review_validation, upload_security
from services.class_service import get_class
from services.errors import ConflictError, NotFoundError
from services.file_utils import guess_mime_type, normalize_strength, sha256_hex

_DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORTS_DIR = Path(os.environ.get("REPORTS_DIR", str(_DEFAULT_REPORTS_DIR))).resolve()


def _report_path(report_id: UUID) -> Path:
    return REPORTS_DIR / f"{report_id}.xlsx"


def _sync_course_name_and_code(
    db: Session,
    user: User,
    course: Course,
    name: Optional[str],
    code: Optional[str],
    class_id: UUID,
) -> Optional[str]:
    """Overwrites course name and code with CP values (same transaction,
    audited course.update, slug follows automatically).
    If CP course_code is already used by another course belonging to the
    same owner, keeps existing code, overwrites name, and returns warning."""
    if not isinstance(course, Course):
        return None

    name_clean = (name or "").strip()
    code_clean = (code or "").strip()

    fields_to_update: dict[str, str] = {}
    warning: Optional[str] = None

    if name_clean and name_clean != course.name:
        fields_to_update["name"] = name_clean

    if code_clean and code_clean != course.code:
        taken = (
            db.scalar(
                select(Course.id).where(
                    Course.owner_id == course.owner_id,
                    Course.code == code_clean,
                    Course.id != course.id,
                ).limit(1)
            )
            if course.owner_id is not None
            else None
        )
        if taken is not None:
            warning = (
                f"Course code '{code_clean}' from Course Policy is already used by another course. "
                f"Kept existing code '{course.code}'."
            )
        else:
            fields_to_update["code"] = code_clean

    if fields_to_update:
        before, after = audit.changes(course, fields_to_update)
        for key, value in fields_to_update.items():
            setattr(course, key, value)
        db.flush()
        if after:
            audit.record(
                db,
                user,
                "course.update",
                course,
                before=before,
                after={**after, "slug": course.slug},
                class_id=class_id,
                summary=f"Updated course from course policy: {', '.join(after)}",
            )

    return warning


def get_replace_impact(db: Session, user: User, class_id: UUID) -> dict[str, int]:
    """Returns counts of all dependent entities under a Class that would be wiped
    if its Course Policy is replaced."""
    get_class(db, user, class_id)

    assessments = db.scalar(
        select(func.count(Assessment.id)).where(Assessment.class_id == class_id)
    ) or 0

    questions = db.scalar(
        select(func.count(Question.id)).where(Question.class_id == class_id)
    ) or 0

    marks_uploads = db.scalar(
        select(func.count(MarksUpload.id)).where(MarksUpload.class_id == class_id)
    ) or 0

    student_marks = db.scalar(
        select(func.count(StudentMark.id)).where(StudentMark.class_id == class_id)
    ) or 0

    students = db.scalar(
        select(func.count(Student.id)).where(Student.class_id == class_id)
    ) or 0

    calculations = db.scalar(
        select(func.count(AttainmentCalculation.id))
        .join(Assessment, AttainmentCalculation.assessment_id == Assessment.id)
        .where(Assessment.class_id == class_id)
    ) or 0

    reports = db.scalar(
        select(func.count(Report.id))
        .join(Assessment, Report.assessment_id == Assessment.id)
        .where(Assessment.class_id == class_id)
    ) or 0

    return {
        "assessments": assessments,
        "questions": questions,
        "marks_uploads": marks_uploads,
        "student_marks": student_marks,
        "students": students,
        "calculations": calculations,
        "reports": reports,
    }


def _wipe_class_dependent_data(db: Session, class_id: UUID) -> None:
    """Wipes all reports, calculations, marks, students, questions, assessments,
    and existing course policy data for a class in a single transaction."""
    # 1. Reports and physical report files
    reports = list(
        db.scalars(
            select(Report)
            .join(Assessment, Report.assessment_id == Assessment.id)
            .where(Assessment.class_id == class_id)
        )
    )
    for rep in reports:
        # Delete generated report file from REPORTS_DIR if it exists
        try:
            p = Path(_report_path(rep.id))
            if p.exists():
                p.unlink()
        except Exception:
            pass
        db.delete(rep)
    db.flush()

    # 2. Attainment calculations and child attainments
    calculations = list(
        db.scalars(
            select(AttainmentCalculation)
            .join(Assessment, AttainmentCalculation.assessment_id == Assessment.id)
            .where(Assessment.class_id == class_id)
        )
    )
    for calc in calculations:
        db.delete(calc)
    db.flush()

    # 3. Marks uploads and student marks
    marks_uploads = list(
        db.scalars(
            select(MarksUpload).where(MarksUpload.class_id == class_id)
        )
    )
    for mu in marks_uploads:
        db.delete(mu)
    db.flush()

    # Any remaining student marks
    for sm in list(db.scalars(select(StudentMark).where(StudentMark.class_id == class_id))):
        db.delete(sm)
    db.flush()

    # 4. Students
    for s in list(db.scalars(select(Student).where(Student.class_id == class_id))):
        db.delete(s)
    db.flush()

    # 5. Question CO mappings & Questions
    for q in list(db.scalars(select(Question).where(Question.class_id == class_id))):
        db.delete(q)
    db.flush()

    # 6. Assessments
    for a in list(db.scalars(select(Assessment).where(Assessment.class_id == class_id))):
        db.delete(a)
    db.flush()

    # 7. Old Course Policies and their documents
    old_policies = list(
        db.scalars(select(CoursePolicy).where(CoursePolicy.class_id == class_id))
    )
    doc_ids = [p.document_id for p in old_policies if p.document_id]
    for p in old_policies:
        db.delete(p)
    db.flush()

    for doc_id in doc_ids:
        doc = db.scalar(select(Document).where(Document.id == doc_id))
        if doc:
            db.delete(doc)
    db.flush()


def extract_course_policy(content: bytes, filename: str, progress=None) -> dict:
    """Runs the CP pipeline on the file. Touches no database, so the worker
    calls it without holding a session (T1.3). Raises if extraction fails.

    Returns {"parsed_data", "validation", "methods"} for `persist_course_policy`.
    `progress`, if given, is called with the name of each step as it starts.
    """
    # A scanned, encrypted or corrupt PDF fails before the LLM is asked (M3.6)
    upload_security.require_readable_pdf(content)
    # Ollama down or model missing -> 503 before anything is extracted or changed
    llm_health.require_llm()

    result = process_cp(content, filename, progress=progress)
    return {
        "parsed_data": result.get("parsed_data") or {},
        "validation": result.get("validation") or {},
        # Which step produced what, recorded on each saved row (T1.2)
        "methods": provenance.cp_methods(content, filename),
    }


def process_and_persist_course_policy(
    db: Session, user: User, *, class_id: UUID, content: bytes, filename: str
) -> tuple[CoursePolicy, dict]:
    """Extraction first, then `persist_course_policy`: a failed extraction
    raises before anything in the database changes."""
    get_class(db, user, class_id)
    extraction = extract_course_policy(content, filename)
    return persist_course_policy(
        db, user, class_id=class_id, content=content, filename=filename, extraction=extraction
    )


_OUTCOME_KINDS = (
    ("course_outcomes", "course_outcome"),
    ("program_outcomes", "program_outcome"),
    ("program_specific_outcomes", "program_specific_outcome"),
)


def dedupe_outcomes(cp_parsed: dict) -> tuple[dict, list[dict]]:
    """CO / PO / PSO codes compared by kind and number ("CO2" = "CO-2" =
    "CO 2"; review_validation.code_key): the first of each code is kept,
    the others dropped (M3.6, B-25). Returns (the lists without duplicates,
    [{"kind", "code" (the kept one), "dropped": {"id", "description"}}])."""
    kept_lists: dict = {}
    dropped: list[dict] = []
    for field, kind in _OUTCOME_KINDS:
        seen: dict[str, str] = {}
        kept = []
        for item in cp_parsed.get(field) or []:
            code = (item.get("id") or "").strip()
            key = review_validation.code_key(kind, code) if code else ""
            if key and key in seen:
                dropped.append({"kind": kind, "code": seen[key],
                                "dropped": {"id": code, "description": item.get("description") or ""}})
                continue
            if key:
                seen[key] = code
            kept.append(item)
        kept_lists[field] = kept
    return kept_lists, dropped


def persist_course_policy(
    db: Session, user: User, *, class_id: UUID, content: bytes, filename: str, extraction: dict
) -> tuple[CoursePolicy, dict]:
    """Saves an extracted Course Policy (`extraction` from `extract_course_policy`).
    Wipes any existing CP and dependent data under `class_id` in ONE transaction,
    then saves the new CP and creates one assessment per component of its
    assessment scheme (T0.12).

    The created assessments and any "no scheme" warning are exposed on the
    returned policy as `auto_assessments` / `assessment_warning`.
    """
    klass = get_class(db, user, class_id)
    require_class_policy_unlocked(db, class_id)

    cp_parsed = extraction["parsed_data"]
    validation = extraction["validation"]
    methods = extraction["methods"]

    # For the audit entry: was there a policy to replace, and what goes with it
    old_policy_id = db.scalar(
        select(CoursePolicy.id).where(CoursePolicy.class_id == class_id).limit(1)
    )
    deleted = get_replace_impact(db, user, class_id)

    # Wipe all previous class data if any exists
    _wipe_class_dependent_data(db, class_id)

    document = Document(
        class_id=class_id,
        document_type="COURSE_POLICY",
        file_name=filename,
        mime_type=guess_mime_type(filename),
        file_size=len(content),
        sha256_hash=sha256_hex(content),
    )
    db.add(document)
    db.flush()

    metadata = cp_parsed.get("metadata") or {}
    cp_year = (metadata.get("academic_year") or "").strip()
    academic_year_notice = None
    if cp_year and cp_year != klass.academic_year:
        old_year = klass.academic_year
        klass.academic_year = cp_year
        db.flush()
        audit.record(
            db, user, "class.update", klass,
            before={"academic_year": old_year},
            after={"academic_year": cp_year},
            class_id=klass.id,
            summary=f"Updated academic year from course policy: {cp_year}",
        )
        academic_year_notice = cp_year

    course = db.get(Course, klass.course_id)
    duplicate_code_warning = None
    if course is not None:
        duplicate_code_warning = _sync_course_name_and_code(
            db,
            user,
            course=course,
            name=metadata.get("course_name"),
            code=metadata.get("course_code"),
            class_id=class_id,
        )

    # Duplicate CO / PO / PSO codes: the first kept, the rest recorded (M3.6, B-25)
    deduped, duplicate_outcomes = dedupe_outcomes(cp_parsed)
    raw_extraction = dict(cp_parsed)
    if duplicate_outcomes:
        raw_extraction["duplicate_outcome_codes"] = duplicate_outcomes
    if academic_year_notice:
        raw_extraction["academic_year_updated"] = academic_year_notice
    if duplicate_code_warning:
        raw_extraction["duplicate_code_warning"] = duplicate_code_warning

    policy = CoursePolicy(
        class_id=class_id,
        document_id=document.id,
        academic_year=klass.academic_year,
        course_name=metadata.get("course_name"),
        course_code=metadata.get("course_code"),
        abbreviation=metadata.get("course_abbreviation"),
        department=metadata.get("department"),
        program=metadata.get("program"),
        semester=metadata.get("semester"),
        credits=metadata.get("credits") or None,
        regulation=metadata.get("regulation"),
        academic_year_from_document=metadata.get("academic_year"),
        raw_extraction=raw_extraction,
        assessment_scheme=cp_parsed.get("assessment_scheme") or [],
        status="VALID" if validation.get("valid") else "NEEDS_REVIEW",
        review_status=REVIEW_DRAFT,
    )
    if academic_year_notice:
        policy.academic_year_updated = academic_year_notice
    if duplicate_code_warning:
        policy.duplicate_code_warning = duplicate_code_warning
    db.add(policy)
    db.flush()

    def _with_dropped(record: dict, kind: str, code: str) -> dict:
        """The kept outcome's provenance also lists the duplicates dropped for it (B-25)."""
        gone = [d["dropped"] for d in duplicate_outcomes if d["kind"] == kind and d["code"] == code]
        return {**record, "duplicates_dropped": gone} if gone else record

    # Rows keyed by kind + number, so "CO-1" in the mapping finds "CO1" (B-25)
    co_by_code: dict[str, CourseOutcome] = {}
    for i, co in enumerate(deduped["course_outcomes"]):
        code = co.get("id")
        if not code:
            continue
        row = CourseOutcome(
            course_policy_id=policy.id, class_id=class_id,
            code=code, description=co.get("description") or "", display_order=i,
            provenance=_with_dropped(provenance.for_outcome(co), "course_outcome", code),
        )
        db.add(row)
        co_by_code[review_validation.code_key("course_outcome", code)] = row

    po_by_code: dict[str, ProgramOutcome] = {}
    for i, po in enumerate(deduped["program_outcomes"]):
        code = po.get("id")
        if not code:
            continue
        row = ProgramOutcome(
            course_policy_id=policy.id,
            code=code, description=po.get("description") or "", display_order=i,
            provenance=_with_dropped(provenance.for_outcome(po, from_regex=methods.get("po_regex", False)),
                                     "program_outcome", code),
        )
        db.add(row)
        po_by_code[review_validation.code_key("program_outcome", code)] = row

    pso_by_code: dict[str, ProgramSpecificOutcome] = {}
    for i, pso in enumerate(deduped["program_specific_outcomes"]):
        code = pso.get("id")
        if not code:
            continue
        row = ProgramSpecificOutcome(
            course_policy_id=policy.id,
            code=code, description=pso.get("description") or "", display_order=i,
            provenance=_with_dropped(provenance.for_outcome(pso, from_regex=methods.get("pso_regex", False)),
                                     "program_specific_outcome", code),
        )
        db.add(row)
        pso_by_code[review_validation.code_key("program_specific_outcome", code)] = row

    db.flush()

    unmapped_targets: list[str] = []
    invalid_strengths: list[str] = []
    co_po_mapping = cp_parsed.get("co_po_mapping") or {}
    # A cell on a dropped duplicate goes to the kept code; one cell per pair (B-25)
    saved_pairs: set = set()
    for co_code, targets in co_po_mapping.items():
        co_row = co_by_code.get(review_validation.code_key("course_outcome", co_code))
        if co_row is None or not isinstance(targets, dict):
            continue
        for target_code, raw_strength in targets.items():
            strength = normalize_strength(raw_strength)
            if strength is None:
                try:
                    as_int = int(str(raw_strength).strip())
                except (ValueError, TypeError):
                    as_int = None
                if as_int is not None:
                    strength = as_int
                else:
                    invalid_strengths.append(f"{co_code} -> {target_code} ({raw_strength!r})")
                    continue
            po_row = po_by_code.get(review_validation.code_key("program_outcome", target_code))
            pso_row = pso_by_code.get(review_validation.code_key("program_specific_outcome", target_code))
            pair = (co_row, po_row or pso_row)
            if pair[1] is not None and pair in saved_pairs:
                continue
            saved_pairs.add(pair)
            cell_provenance = provenance.for_mapping_cell(
                methods, co_code, target_code, raw_strength
            )
            if po_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=po_row.id, pso_id=None, strength=strength,
                    provenance=cell_provenance,
                ))
            elif pso_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=None, pso_id=pso_row.id, strength=strength,
                    provenance=cell_provenance,
                ))
            else:
                unmapped_targets.append(f"{co_code} -> {target_code}")

    # The "Assessments and Mapping to Course Outcomes" table (M2.4): its rows
    # matched to the scheme's cards before the cards are made, so each
    # no-paper card starts with the COs the table ticks for it
    policy.assessment_co_map = build_assessment_co_map(
        cp_parsed.get("assessment_co_table"), policy.assessment_scheme, list(co_by_code),
    )

    klass.setup_status = "active"
    db.flush()
    # Earlier failed extractions of this class are history now (T2.5)
    from services import workflow
    from models.job import KIND_CP_EXTRACT as _CP

    workflow.supersede_failed_jobs(db, _CP, class_id=class_id)

    if unmapped_targets:
        validation = {**validation, "unmapped_co_po_targets": unmapped_targets}
    if invalid_strengths:
        validation = {**validation, "invalid_co_po_strengths": invalid_strengths}
        raw = dict(policy.raw_extraction or {})
        val_map = dict(raw.get("validation") or {})
        val_map["invalid_co_po_strengths"] = invalid_strengths
        raw["validation"] = val_map
        policy.raw_extraction = raw

    db.refresh(policy)

    # Same transaction as the CP save: a failure here rolls the CP back too.
    auto = assessment_service.create_assessments_from_course_policy(db, user, class_id, policy)
    policy.auto_assessments = auto["created"]
    policy.assessment_warning = auto["warning"]

    _audit_course_policy_saved(
        db, user, policy, filename=filename, old_policy_id=old_policy_id, deleted=deleted,
        counts={
            "course_outcomes": len(co_by_code),
            "program_outcomes": len(po_by_code),
            "program_specific_outcomes": len(pso_by_code),
            "created_assessments": len(auto["created"]),
        },
    )

    policy.version = 1
    policy.is_active = True
    return policy, validation


_CP_DELETED_LABELS = {
    "assessments": "assessments", "questions": "questions", "marks_uploads": "marks uploads",
    "student_marks": "student marks", "students": "students", "calculations": "calculations",
    "reports": "reports",
}
_CP_SAVED_LABELS = {
    "course_outcomes": "COs", "program_outcomes": "POs", "program_specific_outcomes": "PSOs",
    "created_assessments": "assessments created",
}


def _audit_course_policy_saved(
    db: Session, user: User, policy: CoursePolicy, *, filename: str,
    old_policy_id: Optional[UUID], deleted: dict, counts: dict,
) -> None:
    """One entry per saved course policy: cp.upload for a class's first
    one, cp.replace when it took an old one (and the class's data) with it.
    Counts and ids only."""
    saved = audit.counts_text(counts, _CP_SAVED_LABELS)
    if old_policy_id is None:
        action, summary = "cp.upload", "Uploaded course policy"
        if saved:
            summary += f" — {saved}"
    else:
        action = "cp.replace"
        taken = audit.counts_text(deleted, _CP_DELETED_LABELS)
        summary = "Replaced course policy — " + (f"deleted {taken}" if taken else "nothing else was deleted")
    audit.record(
        db, user, action, policy,
        before={"course_policy_id": old_policy_id, "deleted": deleted} if old_policy_id else None,
        after={
            "course_policy_id": policy.id, "file_name": filename, **counts,
            "created_assessment_ids": [a.id for a in policy.auto_assessments],
        },
        summary=summary,
    )


LOCKED_MESSAGE = "This course policy is verified and locked. Only an admin can unlock it."


def require_unlocked(policy: CoursePolicy) -> None:
    """A verified Course Policy is locked (T2.2b, DEC-52): no edit, no
    re-verify, no replace (409) until an admin unlocks it."""
    if policy.review_status == REVIEW_APPROVED:
        raise ConflictError(LOCKED_MESSAGE)


def require_class_policy_unlocked(db: Session, class_id: UUID) -> None:
    """For a Course Policy upload: refused (409) while the class's current
    policy is verified. Checked when the job is queued and again when it
    saves, in case the policy was verified in between."""
    status = db.scalar(select(CoursePolicy.review_status).where(CoursePolicy.class_id == class_id).limit(1))
    if status == REVIEW_APPROVED:
        raise ConflictError(LOCKED_MESSAGE)


def get_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    policy = db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.id == course_policy_id)
        .options(
            selectinload(CoursePolicy.course_outcomes),
            selectinload(CoursePolicy.program_outcomes),
            selectinload(CoursePolicy.program_specific_outcomes),
            selectinload(CoursePolicy.co_po_mappings),
        )
    )
    if policy is None or not access.can_access_class(db, user, policy.class_id):
        raise NotFoundError(f"Course Policy {course_policy_id} not found.")
    policy.version = 1
    policy.is_active = True
    policy.assessment_scheme_rows = scheme_rows(policy.assessment_scheme)
    policy.assessment_cards = scheme_cards(policy.assessment_scheme)
    policy.academic_year_updated = getattr(policy, "academic_year_updated", None) or (policy.raw_extraction or {}).get("academic_year_updated")
    policy.duplicate_code_warning = getattr(policy, "duplicate_code_warning", None) or (policy.raw_extraction or {}).get("duplicate_code_warning")
    policy.assessment_warning = getattr(policy, "assessment_warning", None) or (policy.raw_extraction or {}).get("assessment_warning")
    return policy


def scheme_cards(scheme) -> list[dict]:
    """The cards the assessment scheme makes, in order (TEE and totals make
    none): the rows of the review's "COs tested by each assessment" grid
    (M2.4). [{"name", "scheme_index", "type"}]."""
    components, _ = build_assessment_components(scheme)
    return [{"name": c["name"], "scheme_index": c["scheme_index"], "type": c["type"]} for c in components]


def scheme_rows(scheme) -> list[dict]:
    """What each row of the assessment scheme reads as (for the review page,
    T2.2), one entry per row in the same order: the assessment type, marks
    and scaled marks of the card(s) it would make, how many cards, and
    whether it is a total row that makes none. Read-only: worked out with
    the same rules that create the cards (modules/cp/assessment_scheme.py)."""
    rows = []
    for item in scheme if isinstance(scheme, list) else []:
        components, skipped = build_assessment_components([item]) if isinstance(item, dict) else ([], [])
        first = components[0] if components else {}
        explicit_type = item.get("type") if isinstance(item, dict) else None
        row_type = explicit_type or first.get("type")
        name = str(item.get("assessment_type") or "") if isinstance(item, dict) else ""
        # The TEE gets no card and is not in attainment (T4.1b, DEC-91)
        term_end = is_term_end(name, row_type or (map_assessment_type(name)[0] if name else None))
        # A total row (ICA, Total) adds up other rows: no card of its own (DEC-95, NEW-15)
        total_row = is_aggregate(name) and not term_end
        if (term_end or total_row) and not components:
            # No card, but the row's marks are still shown
            raw, scaled = _parse_marks(str(item.get("weightage") or ""), str(item.get("rules") or ""))
            first = {"total_marks": raw, "scaled_marks": scaled}
        rows.append({
            "type": row_type or (TERM_END_TYPE if term_end else None),
            "total_marks": first.get("total_marks"),
            "scaled_marks": first.get("scaled_marks"),
            "cards": len(components),
            "in_attainment": not term_end,
            "is_total": total_row or (bool(skipped) and not term_end),
            "note": first.get("note"),
        })
    return rows


def approve_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """Marks a Course Policy as verified by `user` (its owner or an admin).
    Refused (409, with the list in error.details.errors) while validation
    finds blocking errors (T2.1, DEC-45); warnings do not block.
    Flushes only — the caller owns the transaction."""
    policy = get_course_policy(db, user, course_policy_id)
    require_unlocked(policy)
    errors = review_validation.validate_course_policy(db, policy)["errors"]
    if errors:
        raise ConflictError(
            review_validation.blocking_message(errors, "course policy"), details={"errors": errors}
        )
    was = policy.review_status
    klass = db.get(Class, policy.class_id) if getattr(policy, "class_id", None) else None
    course = db.get(Course, klass.course_id) if klass else None
    duplicate_warning = None
    if course is not None:
        duplicate_warning = _sync_course_name_and_code(
            db,
            user,
            course=course,
            name=policy.course_name,
            code=policy.course_code,
            class_id=policy.class_id,
        )
        if duplicate_warning:
            raw = dict(policy.raw_extraction or {})
            raw["duplicate_code_warning"] = duplicate_warning
            policy.raw_extraction = raw
            policy.duplicate_code_warning = duplicate_warning

    policy.review_status = REVIEW_APPROVED
    policy.reviewed_by = user.id
    policy.reviewed_at = datetime.now(timezone.utc)
    db.flush()
    # The no-paper cards follow the CO x assessment table as verified (M2.4)
    applied = assessment_service.apply_assessment_co_map(db, policy)
    audit.record(
        db, user, "cp.verify", policy,
        before={"review_status": was},
        after={"review_status": REVIEW_APPROVED, **({"cards_cos_updated": applied["changed"]} if applied["changed"] else {})},
        summary="Marked the course policy as verified",
    )
    return policy


def reopen_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """Kept for old clients only (T2.2b): a verified policy is locked and
    only an admin can unlock it (`unlock_course_policy`), so this refuses a
    verified policy (409) and leaves a draft one as it is."""
    policy = get_course_policy(db, user, course_policy_id)
    require_unlocked(policy)
    return policy


def unlock_course_policy(db: Session, user: User, course_policy_id: UUID) -> CoursePolicy:
    """Admin only (anyone else 404, the owner included): puts a verified
    Course Policy back to DRAFT and clears who verified it, so it can be
    edited, replaced and verified again (T2.2b). The calculations and
    reports of all the class's assessments are deleted in the same
    transaction (T2.4). A draft one is returned unchanged. Flushes only."""
    from services import workflow

    policy = get_course_policy(db, user, course_policy_id)
    if not access.is_admin(user):
        raise NotFoundError(f"Course Policy {course_policy_id} not found.")
    if policy.review_status != REVIEW_APPROVED:
        return policy
    before = {
        "review_status": REVIEW_APPROVED, "reviewed_by": policy.reviewed_by, "reviewed_at": policy.reviewed_at,
    }
    # Every result of the class was built on this policy (T2.4, DEC-71)
    deleted = workflow.delete_results(db, workflow.class_assessment_ids(db, policy.class_id))
    policy.review_status = REVIEW_DRAFT
    policy.reviewed_by = None
    policy.reviewed_at = None
    db.flush()
    taken = audit.counts_text(deleted, {"calculations": "calculations", "reports": "reports"})
    audit.record(
        db, user, "cp.unlock", policy,
        before={**before, "deleted": deleted}, after={"review_status": REVIEW_DRAFT},
        summary="Unlocked the course policy (not verified)" + (f" — deleted {taken}" if taken else ""),
    )
    return policy


def unlock_impact(db: Session, user: User, course_policy_id: UUID) -> dict[str, int]:
    """Admin only: the calculations and reports of the class's assessments
    that unlocking the policy would delete."""
    from services import workflow

    policy = get_course_policy(db, user, course_policy_id)
    if not access.is_admin(user):
        raise NotFoundError(f"Course Policy {course_policy_id} not found.")
    return workflow.results_impact(db, workflow.class_assessment_ids(db, policy.class_id))


def list_course_policies_for_class(db: Session, user: User, class_id: UUID) -> list[CoursePolicy]:
    get_class(db, user, class_id)
    policies = list(
        db.scalars(
            select(CoursePolicy)
            .where(CoursePolicy.class_id == class_id)
            .order_by(CoursePolicy.created_at.desc())
        )
    )
    for p in policies:
        p.version = 1
        p.is_active = True
        p.duplicate_code_warning = getattr(p, "duplicate_code_warning", None) or (p.raw_extraction or {}).get("duplicate_code_warning")
    return policies


def get_latest_course_policy_for_class(
    db: Session, user: User, class_id: UUID
) -> Optional[CoursePolicy]:
    """The Course Policy for a Class, or None."""
    get_class(db, user, class_id)
    policy = db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.class_id == class_id)
        .order_by(CoursePolicy.created_at.desc())
        .limit(1)
        .options(selectinload(CoursePolicy.course_outcomes))
    )
    if policy is not None:
        policy.version = 1
        policy.is_active = True
        policy.duplicate_code_warning = getattr(policy, "duplicate_code_warning", None) or (policy.raw_extraction or {}).get("duplicate_code_warning")
    return policy

