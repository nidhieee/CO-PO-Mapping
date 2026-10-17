"""Class endpoints.

A Class is one specific academic cohort/offering of a Course — e.g.
"DS / 2026 / B.Tech CE-A". Academic year is part of its identity, so the
same Course run in two different years is always two separate Class
records with independent students, Course Policies, assessments, and
attainment history.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from auth import current_user
from database import get_db
from models import User
from schemas.class_ import (
    ClassCreate,
    ClassRead,
    ClassReportResponse,
    ClassReportStatusResponse,
    ClassUpdate,
)
from schemas.common import DeleteImpact
from services import cascade_delete, class_report_service, class_service

router = APIRouter(tags=["Classes"])


@router.post(
    "/courses/{course_id}/classes", response_model=ClassRead, status_code=status.HTTP_201_CREATED,
    summary="Create a class", description="Creates one academic-year offering of a Course. Fails with 409 if a class with the same name already exists for this course in this academic year.",
)
def create_class(course_id: UUID, body: ClassCreate, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ClassRead:
    klass = class_service.create_class(db, user, course_id=course_id, **body.model_dump())
    db.commit()
    db.refresh(klass)
    return klass


@router.get(
    "/courses/{course_id}/classes", response_model=list[ClassRead],
    summary="List a course's classes", description="Lists Classes for a Course. Excludes draft classes by default.",
)
def list_classes(
    course_id: UUID,
    include_drafts: bool = False,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> list[ClassRead]:
    return class_service.list_classes_for_course(db, user, course_id, include_drafts=include_drafts)


@router.get(
    "/courses/{course_id}/classes/by-slug/{slug}", response_model=ClassRead,
    summary="Get a class by its URL slug",
    description="Resolves a Class's readable URL segment within its Course (drafts included). 404 if not found.",
)
def get_class_by_slug(course_id: UUID, slug: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ClassRead:
    return class_service.get_class_by_slug(db, user, course_id, slug)


@router.get(
    "/classes/{class_id}", response_model=ClassRead,
    summary="Get a class", description="Fetches one Class by its UUID.",
)
def get_class(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ClassRead:
    return class_service.get_class(db, user, class_id)


@router.patch(
    "/classes/{class_id}", response_model=ClassRead,
    summary="Update a class", description="Partially updates a Class's fields (not its course_id or academic_year).",
)
def update_class(class_id: UUID, body: ClassUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)) -> ClassRead:
    klass = class_service.update_class(db, user, class_id, **body.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(klass)
    return klass


@router.get(
    "/classes/{class_id}/delete-impact", response_model=DeleteImpact,
    summary="Get impact of deleting a class",
    description="Counts of everything that deleting this Class will permanently remove.",
)
def get_class_delete_impact(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> DeleteImpact:
    return DeleteImpact(**cascade_delete.class_delete_impact(db, user, class_id))


@router.delete(
    "/classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a class",
    description=(
        "Deletes a Class and everything under it — its course policy, students, assessments, "
        "questions, marks, calculations and reports — in ONE transaction."
    ),
)
def delete_class(class_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)) -> None:
    try:
        cascade_delete.delete_class_tree(db, user, class_id)
        db.commit()
    except Exception:
        # ONE transaction: any failure leaves every row in place
        db.rollback()
        raise


@router.post(
    "/classes/{class_id}/report",
    response_model=ClassReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate class attainment report",
    description="Generates the class attainment workbook in the DLD template layout with live formulas. Enabled only when every counted assessment has a calculation.",
)
def generate_class_report(
    class_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> ClassReportResponse:
    doc, _ = class_report_service.generate_class_report(db, user, class_id)
    db.commit()
    db.refresh(doc)
    return ClassReportResponse(
        document_id=doc.id,
        class_id=class_id,
        generated_at=doc.uploaded_at,
        file_name=doc.file_name,
        file_size=doc.file_size or 0,
    )


@router.get(
    "/classes/{class_id}/report/download",
    summary="Download class attainment report",
    description="Downloads the generated class attainment workbook (.xlsx). Owner/admin only; others 404.",
)
def download_class_report(
    class_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> FileResponse:
    klass, path = class_report_service.get_class_report_path_for_download(db, user, class_id)
    db.commit()
    safe_name = klass.class_name.replace(" ", "_").replace("/", "-")
    return FileResponse(
        path,
        filename=f"Class_Attainment_{safe_name}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get(
    "/classes/{class_id}/report/status",
    response_model=ClassReportStatusResponse,
    summary="Get class attainment report status",
    description="Checks whether all counted assessments are calculated and whether a report has already been generated.",
)
def get_class_report_status(
    class_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> ClassReportStatusResponse:
    status_dict = class_report_service.get_class_report_status(db, user, class_id)
    return ClassReportStatusResponse(**status_dict)
