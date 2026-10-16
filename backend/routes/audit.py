"""Audit log endpoints (T1.5) — read only. Entries are written by the
services, in the same transaction as the change they describe."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.audit import AuditPage
from services import audit

router = APIRouter(tags=["Audit"])

_LIMIT = Query(audit.DEFAULT_PAGE_SIZE, ge=1, le=audit.MAX_PAGE_SIZE, description="Entries per page.")
_BEFORE = Query(None, description="Only entries older than this time: pass the previous page's `next_before`.")


def _to_page(result) -> AuditPage:
    entries, next_before = result
    return AuditPage(items=entries, next_before=next_before)


@router.get(
    "/classes/{class_id}/audit", response_model=AuditPage,
    summary="History of a class",
    description=(
        "What was done in this class — the class itself, its course policy and its "
        "assessments — newest first. Owner or admin only; anyone else gets 404."
    ),
)
def get_class_audit(
    class_id: UUID, limit: int = _LIMIT, before: Optional[datetime] = _BEFORE,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> AuditPage:
    return _to_page(audit.list_for_class(db, user, class_id, limit=limit, before=before))


@router.get(
    "/assessments/{assessment_id}/audit", response_model=AuditPage,
    summary="History of an assessment",
    description="What was done to this assessment, newest first. Owner or admin only; anyone else gets 404.",
)
def get_assessment_audit(
    assessment_id: UUID, limit: int = _LIMIT, before: Optional[datetime] = _BEFORE,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> AuditPage:
    return _to_page(audit.list_for_assessment(db, user, assessment_id, limit=limit, before=before))


@router.get(
    "/audit", response_model=AuditPage,
    summary="The whole audit log (admin)",
    description=(
        "Every entry, newest first, including those of courses and classes that were "
        "deleted since. Admin only; anyone else gets 404."
    ),
)
def get_audit(
    actor: Optional[UUID] = Query(None, description="User id of who did it."),
    action: Optional[str] = Query(None, description="Exact action, e.g. `cp.replace`."),
    course: Optional[UUID] = Query(None, description="Course id (works for deleted courses too)."),
    date_from: Optional[datetime] = Query(None, description="Entries at or after this time."),
    date_to: Optional[datetime] = Query(None, description="Entries at or before this time."),
    limit: int = _LIMIT, before: Optional[datetime] = _BEFORE,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> AuditPage:
    return _to_page(audit.list_all(
        db, user, actor=actor, action=action, course=course,
        date_from=date_from, date_to=date_to, limit=limit, before=before,
    ))
