"""Course Policy endpoints — upload a CP PDF once, then fetch the
persisted, normalized result without re-running AI extraction.

The upload only queues a background job (T1.3); the worker extracts and
saves. Progress and the result are read from /jobs/{id} (routes/jobs.py).
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.class_ import CoursePolicyReplaceImpact
from schemas.common import UnlockImpact, ValidationReport
from schemas.course_policy import (
    AssessmentCoMapUpdate,
    CoursePolicyRead,
    CoursePolicySummary,
    CoursePolicyUpdate,
    MappingCellRead,
    MappingCellUpdate,
    OutcomeCreate,
    OutcomeRead,
    OutcomeUpdate,
    SchemeItemCreate,
    SchemeItemUpdate,
)
from schemas.job import JobAccepted
from services import course_policy_edit_service as cp_edit
from services import db_errors
from services import course_policy_service, job_service, upload_security
from services.errors import DatabaseUnavailableError, ServiceError, UnsupportedFileTypeError
from services.file_utils import read_upload_limited

logger = logging.getLogger("attainx.api")
router = APIRouter(tags=["Course Policies"])

DATABASE_UNAVAILABLE_MESSAGE = "Database unavailable, please try again"


@router.get(
    "/classes/{class_id}/course-policy/replace-impact", response_model=CoursePolicyReplaceImpact,
    summary="Get impact of replacing a class's Course Policy",
    description="Returns counts of all dependent entities (assessments, questions, marks, calculations, reports) that would be permanently deleted.",
)
def get_course_policy_replace_impact(
    class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> CoursePolicyReplaceImpact:
    counts = course_policy_service.get_replace_impact(db, user, class_id)
    return CoursePolicyReplaceImpact(**counts)


def _queue_course_policy(db: Session, user: User, class_id: UUID, content: bytes, filename: str) -> UUID:
    job = job_service.enqueue_cp_job(db, user, class_id=class_id, content=content, filename=filename)
    try:
        db.commit()
    except Exception:
        job_service.remove_temp_file(job.temp_file_path)
        raise
    return job.id


@router.post(
    "/classes/{class_id}/course-policy", response_model=JobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload or replace a Course Policy",
    description=(
        "Checks the request, stores the PDF in the temp folder and queues a background "
        "extraction job; answers 202 with its `job_id` (poll `GET /jobs/{job_id}`). "
        "503 if the AI service is not running, 409 if this class already has a queued "
        "or running Course Policy job, or while the class's policy is verified (locked until "
        "an admin unlocks it). When the job succeeds, any Course Policy the "
        "class already had is permanently replaced and all dependent class data wiped "
        "in ONE atomic transaction, and one assessment is created per component of the "
        "policy's assessment scheme (the job's `result`). A failed job changes nothing."
    ),
)
async def upload_course_policy(
    class_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(current_user)
) -> JobAccepted:
    upload_security.check_upload_rate_limit(user.id)
    if not (file.filename or "").lower().endswith(".pdf"):
        raise UnsupportedFileTypeError("Only PDF files are accepted.")

    content = await read_upload_limited(file)
    upload_security.validate_pdf_upload(content)
    clean_filename = upload_security.sanitize_filename(file.filename)

    try:
        # Database and Ollama checks block: keep them off the event loop
        job_id = await run_in_threadpool(_queue_course_policy, db, user, class_id, content, clean_filename)
    except (ServiceError, HTTPException):
        raise
    except DBAPIError as exc:
        db.rollback()
        # Only a connection problem is "unavailable" (NEW-23); a missing column
        # (migration not applied) or another statement error is a server error
        if not db_errors.is_connection_error(exc):
            raise
        # The database's fault, not the document's: say so (T1.2)
        logger.exception("Database unavailable during Course Policy upload for class %s", class_id)
        raise DatabaseUnavailableError(DATABASE_UNAVAILABLE_MESSAGE) from exc
    return JobAccepted(job_id=job_id)


@router.get(
    "/classes/{class_id}/course-policies", response_model=list[CoursePolicySummary],
    summary="List a class's course policy",
    description="The Course Policy persisted for this Class.",
)
def list_course_policies(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[CoursePolicySummary]:
    return course_policy_service.list_course_policies_for_class(db, user, class_id)


@router.get(
    "/course-policies/{course_policy_id}", response_model=CoursePolicyRead,
    summary="Get a course policy",
    description="Fetches the full persisted Course Policy, including its COs, POs, PSOs, and mappings.",
)
def get_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    return course_policy_service.get_course_policy(db, user, course_policy_id)


@router.post(
    "/course-policies/{course_policy_id}/approve", response_model=CoursePolicyRead,
    summary="Mark a course policy as verified",
    description=(
        "Runs `GET /course-policies/{id}/validate` first: any blocking error -> 409 with the "
        "list in `error.details.errors` (warnings do not block). Then sets review_status to "
        "APPROVED and records who verified it and when. A verified policy is locked: every edit, "
        "replace and a second verify answer 409 until an admin unlocks it. "
        "Owner or admin only; anyone else gets 404."
    ),
)
def approve_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    course_policy_service.approve_course_policy(db, user, course_policy_id)
    db.commit()
    return course_policy_service.get_course_policy(db, user, course_policy_id)


@router.post(
    "/course-policies/{course_policy_id}/reopen", response_model=CoursePolicyRead, deprecated=True,
    summary="Reopen a verified course policy (removed)",
    description=(
        "Faculty can no longer reopen a verified policy (T2.2b): 409 for a verified one "
        "(an admin uses `POST /course-policies/{id}/unlock`); a draft one is returned unchanged."
    ),
)
def reopen_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    return course_policy_service.reopen_course_policy(db, user, course_policy_id)



@router.get(
    "/course-policies/{course_policy_id}/unlock-impact", response_model=UnlockImpact,
    summary="What unlocking the course policy would delete (admin)",
    description="Admin only; anyone else 404. The calculations and reports of all the class's assessments.",
)
def course_policy_unlock_impact(
    course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> UnlockImpact:
    return UnlockImpact(**course_policy_service.unlock_impact(db, user, course_policy_id))


@router.post(
    "/course-policies/{course_policy_id}/unlock", response_model=CoursePolicyRead,
    summary="Unlock a verified course policy (admin)",
    description=(
        "Admin only; anyone else (the owner included) gets 404. Sets review_status back to "
        "DRAFT and clears who verified it and when, so the policy can be edited, replaced and "
        "verified again; the calculations and reports of all the class's assessments are "
        "deleted in the same transaction (T2.4). Audited as cp.unlock. A draft policy is "
        "returned unchanged."
    ),
)
def unlock_course_policy(course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> CoursePolicyRead:
    course_policy_service.unlock_course_policy(db, user, course_policy_id)
    db.commit()
    return course_policy_service.get_course_policy(db, user, course_policy_id)


# ── Review edits (T2.1) ─────────────────────────────────────────────────────
# Owner or admin only; anyone else 404. A verified (APPROVED) policy is
# locked: every write here answers 409 until an admin unlocks it (T2.2b).
# Every write is audited (cp.edit). Last save wins.

@router.patch(
    "/course-policies/{course_policy_id}", response_model=CoursePolicyRead,
    summary="Edit a course policy's details",
    description=(
        "Changes only the fields sent (null clears). A new course name, code or abbreviation also "
        "renames the class's Course (its slug follows); a code already used by another of the "
        "owner's courses -> 409 with `error.details.field` = \"course_code\"."
    ),
)
def update_course_policy(
    course_policy_id: UUID, body: CoursePolicyUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> CoursePolicyRead:
    cp_edit.update_metadata(db, user, course_policy_id, body.model_dump(exclude_unset=True))
    db.commit()
    return course_policy_service.get_course_policy(db, user, course_policy_id)


def _add_outcome_routes(segment: str, kind: str, noun: str) -> None:
    """POST / PATCH / DELETE for one of the CO, PO and PSO lists."""

    @router.post(
        f"/course-policies/{{course_policy_id}}/{segment}", response_model=OutcomeRead,
        status_code=status.HTTP_201_CREATED, summary=f"Add a {noun}",
        description=f"409 if the code is already used in this policy; 422 if it is not of the form {noun}1.",
        name=f"create_{kind}",
    )
    def create(
        course_policy_id: UUID, body: OutcomeCreate,
        db: Session = Depends(get_db), user: User = Depends(current_user),
    ) -> OutcomeRead:
        row = cp_edit.create_outcome(db, user, course_policy_id, kind, body.model_dump())
        db.commit()
        return OutcomeRead.model_validate(row)

    @router.patch(
        f"/course-policies/{{course_policy_id}}/{segment}/{{outcome_id}}", response_model=OutcomeRead,
        summary=f"Edit a {noun}", description="Changes only the fields sent. 409 if the new code is already used.",
        name=f"update_{kind}",
    )
    def update(
        course_policy_id: UUID, outcome_id: UUID, body: OutcomeUpdate,
        db: Session = Depends(get_db), user: User = Depends(current_user),
    ) -> OutcomeRead:
        row = cp_edit.update_outcome(
            db, user, course_policy_id, kind, outcome_id, body.model_dump(exclude_unset=True)
        )
        db.commit()
        return OutcomeRead.model_validate(row)

    @router.delete(
        f"/course-policies/{{course_policy_id}}/{segment}/{{outcome_id}}",
        status_code=status.HTTP_204_NO_CONTENT, summary=f"Delete a {noun}",
        description=(
            f"409 while the {noun} is still used (mapping cells"
            + (", question CO tags" if kind == cp_edit.KIND_CO else "")
            + "), naming each use in the message and in `error.details.used_in`."
        ),
        name=f"delete_{kind}",
    )
    def delete(
        course_policy_id: UUID, outcome_id: UUID,
        db: Session = Depends(get_db), user: User = Depends(current_user),
    ) -> None:
        cp_edit.delete_outcome(db, user, course_policy_id, kind, outcome_id)
        db.commit()


_add_outcome_routes("course-outcomes", cp_edit.KIND_CO, "CO")
_add_outcome_routes("program-outcomes", cp_edit.KIND_PO, "PO")
_add_outcome_routes("program-specific-outcomes", cp_edit.KIND_PSO, "PSO")


@router.put(
    "/course-policies/{course_policy_id}/mapping", response_model=MappingCellRead,
    summary="Set one CO × PO/PSO mapping cell",
    description=(
        "Strength 1–3, or null to clear the cell. Exactly one of po_id / pso_id. "
        "422 if the CO, PO or PSO is not in this policy."
    ),
)
def set_mapping_cell(
    course_policy_id: UUID, body: MappingCellUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> MappingCellRead:
    cell = cp_edit.set_mapping_cell(
        db, user, course_policy_id, co_id=body.co_id, po_id=body.po_id, pso_id=body.pso_id,
        strength=body.strength,
    )
    result = MappingCellRead(
        co_id=body.co_id, po_id=body.po_id, pso_id=body.pso_id,
        strength=cell.strength if cell is not None else None,
        id=cell.id if cell is not None else None,
    )
    db.commit()
    return result


@router.put(
    "/course-policies/{course_policy_id}/assessment-co-map", response_model=CoursePolicyRead,
    summary="Set the COs tested by each assessment",
    description=(
        "Replaces the whole CO × assessment table (the course policy's \"Assessments and Mapping to Course "
        "Outcomes\", M2.4): one entry per component with its scheme row, card and CO codes (codes of this "
        "policy's COs, else 422). 409 while the policy is verified; owner or admin, else 404. The class's "
        "no-paper cards without verified marks or results take the new COs. Returns the policy."
    ),
)
def set_assessment_co_map(
    course_policy_id: UUID, body: AssessmentCoMapUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> CoursePolicyRead:
    policy = cp_edit.set_assessment_co_map(
        db, user, course_policy_id, [e.model_dump() for e in body.entries]
    )
    result = CoursePolicyRead.model_validate(policy)
    db.commit()
    return result


@router.post(
    "/course-policies/{course_policy_id}/assessment-scheme", response_model=list[dict],
    status_code=status.HTTP_201_CREATED, summary="Add an assessment scheme item",
    description="Appends a row to the policy's assessment scheme and returns the whole scheme.",
)
def add_scheme_item(
    course_policy_id: UUID, body: SchemeItemCreate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[dict]:
    scheme = cp_edit.add_scheme_item(db, user, course_policy_id, body.model_dump())
    db.commit()
    return scheme


@router.patch(
    "/course-policies/{course_policy_id}/assessment-scheme/{index}", response_model=list[dict],
    summary="Edit an assessment scheme item",
    description="`index` is the item's 0-based position. Returns the whole scheme; 404 for a position that does not exist.",
)
def update_scheme_item(
    course_policy_id: UUID, index: int, body: SchemeItemUpdate,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[dict]:
    scheme = cp_edit.update_scheme_item(
        db, user, course_policy_id, index, body.model_dump(exclude_unset=True)
    )
    db.commit()
    return scheme


@router.delete(
    "/course-policies/{course_policy_id}/assessment-scheme/{index}", response_model=list[dict],
    summary="Delete an assessment scheme item",
    description="Removes the item at the 0-based `index` and returns the remaining scheme.",
)
def delete_scheme_item(
    course_policy_id: UUID, index: int,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[dict]:
    scheme = cp_edit.delete_scheme_item(db, user, course_policy_id, index)
    db.commit()
    return scheme


@router.get(
    "/course-policies/{course_policy_id}/validate", response_model=ValidationReport,
    summary="Check a course policy before verifying it",
    description=(
        "Blocking `errors` and non-blocking `warnings`, each {code, message, ref}; "
        "the Phase 2 validation rules in docs/PLAN.md."
    ),
)
def validate_course_policy(
    course_policy_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user),
) -> ValidationReport:
    return cp_edit.validate(db, user, course_policy_id)
