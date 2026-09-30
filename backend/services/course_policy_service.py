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

from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from models import (
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    Document,
    ProgramOutcome,
    ProgramSpecificOutcome,
)
from modules.cp.cp_service import process_cp
from services.class_service import get_class
from services.errors import NotFoundError
from services.file_utils import guess_mime_type, normalize_strength, sha256_hex


def process_and_persist_course_policy(
    db: Session, *, class_id: UUID, content: bytes, filename: str
) -> tuple[CoursePolicy, dict]:
    """Runs the existing CP pipeline and persists its output under `class_id`.

    Returns (CoursePolicy, validation_dict). Raises NotFoundError if the
    Class doesn't exist. Does not catch AI/parsing exceptions from
    process_cp — routes are responsible for translating unexpected
    exceptions from that call into an AIExtractionError.
    """
    klass = get_class(db, class_id)

    result = process_cp(content, filename)
    cp_parsed = result.get("parsed_data") or {}
    validation = result.get("validation") or {}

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
        raw_extraction=cp_parsed,
        assessment_scheme=cp_parsed.get("assessment_scheme") or [],
        status="VALID" if validation.get("valid") else "NEEDS_REVIEW",
    )
    db.add(policy)
    db.flush()

    co_by_code: dict[str, CourseOutcome] = {}
    for i, co in enumerate(cp_parsed.get("course_outcomes") or []):
        code = co.get("id")
        if not code:
            continue
        row = CourseOutcome(
            course_policy_id=policy.id, class_id=class_id,
            code=code, description=co.get("description") or "", display_order=i,
        )
        db.add(row)
        co_by_code[code] = row

    po_by_code: dict[str, ProgramOutcome] = {}
    for i, po in enumerate(cp_parsed.get("program_outcomes") or []):
        code = po.get("id")
        if not code:
            continue
        row = ProgramOutcome(
            course_policy_id=policy.id,
            code=code, description=po.get("description") or "", display_order=i,
        )
        db.add(row)
        po_by_code[code] = row

    pso_by_code: dict[str, ProgramSpecificOutcome] = {}
    for i, pso in enumerate(cp_parsed.get("program_specific_outcomes") or []):
        code = pso.get("id")
        if not code:
            continue
        row = ProgramSpecificOutcome(
            course_policy_id=policy.id,
            code=code, description=pso.get("description") or "", display_order=i,
        )
        db.add(row)
        pso_by_code[code] = row

    db.flush()  # assign IDs before building mapping rows

    unmapped_targets: list[str] = []
    invalid_strengths: list[str] = []
    co_po_mapping = cp_parsed.get("co_po_mapping") or {}
    for co_code, targets in co_po_mapping.items():
        co_row = co_by_code.get(co_code)
        if co_row is None or not isinstance(targets, dict):
            continue
        for target_code, raw_strength in targets.items():
            strength = normalize_strength(raw_strength)
            if strength is None:
                # Extraction produced a strength value that isn't 1/2/3 or
                # H/M/L (e.g. a checkmark with no legend) — skip rather than
                # guess; surfaced back to the caller so it's visible, not
                # silently dropped or crashing the whole upload.
                invalid_strengths.append(f"{co_code} -> {target_code} ({raw_strength!r})")
                continue
            po_row = po_by_code.get(target_code)
            pso_row = pso_by_code.get(target_code)
            if po_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=po_row.id, pso_id=None, strength=strength,
                ))
            elif pso_row is not None:
                db.add(COPOMapping(
                    course_policy_id=policy.id, co_id=co_row.id,
                    po_id=None, pso_id=pso_row.id, strength=strength,
                ))
            else:
                # Extracted mapping references a PO/PSO code that wasn't
                # itself extracted as a program outcome — skip rather than
                # guess; surfaced back to the caller so it's visible, not
                # silently dropped.
                unmapped_targets.append(f"{co_code} -> {target_code}")

    db.flush()

    if unmapped_targets:
        validation = {**validation, "unmapped_co_po_targets": unmapped_targets}
    if invalid_strengths:
        validation = {**validation, "invalid_co_po_strengths": invalid_strengths}

    db.refresh(policy)
    return policy, validation


def get_course_policy(db: Session, course_policy_id: UUID) -> CoursePolicy:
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
    if policy is None:
        raise NotFoundError(f"Course Policy {course_policy_id} not found.")
    return policy


def list_course_policies_for_class(db: Session, class_id: UUID) -> list[CoursePolicy]:
    get_class(db, class_id)
    return list(
        db.scalars(
            select(CoursePolicy)
            .where(CoursePolicy.class_id == class_id)
            .order_by(CoursePolicy.created_at.desc())
        )
    )


def get_latest_course_policy_for_class(db: Session, class_id: UUID) -> Optional[CoursePolicy]:
    """The most recently persisted Course Policy for a Class, or None.
    Used by the QP/marks persistence flows to know which CO set to
    validate/map questions against."""
    return db.scalar(
        select(CoursePolicy)
        .where(CoursePolicy.class_id == class_id)
        .order_by(CoursePolicy.created_at.desc())
        .limit(1)
        .options(selectinload(CoursePolicy.course_outcomes))
    )
