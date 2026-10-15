"""Readable URL slugs for courses, classes and assessments (UX-04).

A slug is the lowercase, hyphenated form of the item's abbreviation (or
its name when there is no abbreviation), e.g. /dm/btech-aids-a/mt-1.

  course slugs      unique among their owner's courses (T1.1)
  class slugs       unique within their course
  assessment slugs  unique within their class

A clash gets "-2", "-3", ... appended. Slugs are assigned here, in one
place, by a session `before_flush` hook: every new row gets one, and a row
whose abbreviation/name changed gets a fresh one — so no code path that
creates or renames a row can forget. IDs stay the only thing the API uses
internally; a slug is only ever resolved to a row by the by-slug lookups.
"""

import re
import unicodedata

from sqlalchemy import event, select
from sqlalchemy.orm import Session, attributes

from models.assessment import Assessment
from models.course import Class, Course

# Top-level frontend routes a course slug must never shadow.
RESERVED_COURSE_SLUGS = frozenset(
    {"dashboard", "api", "login", "profile", "help", "admin", "_next"}
)
# Class-level frontend routes an assessment slug must never shadow
# (/<course>/<class>/course-policy is the course policy review page, T2.2).
RESERVED_ASSESSMENT_SLUGS = frozenset({"course-policy"})
SLUG_MAX_LENGTH = 60


def slugify(text, fallback: str = "item") -> str:
    """"B.Tech AIDS – A" -> "b-tech-aids-a"; `fallback` when nothing usable is left."""
    ascii_text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:SLUG_MAX_LENGTH].strip("-") or fallback


def unique_slug(base: str, taken) -> str:
    """`base`, or the first of base-2, base-3, ... not in `taken`."""
    if base not in taken:
        return base
    number = 2
    while f"{base}-{number}" in taken:
        number += 1
    return f"{base}-{number}"


# model -> (source of the slug, parent column or None, fallback word)
def _course_source(course: Course):
    return course.abbreviation or course.name


def _class_source(klass: Class):
    return klass.abbreviation or klass.class_name


def _assessment_source(assessment: Assessment):
    return assessment.name


_RULES = {
    Course: (_course_source, "owner_id", "course", ("abbreviation", "name")),
    Class: (_class_source, "course_id", "class", ("abbreviation", "class_name")),
    Assessment: (_assessment_source, "class_id", "assessment", ("name",)),
}


def _taken_slugs(session: Session, obj, parent_column, pending: dict) -> set:
    """Slugs already used by the row's siblings: in the database and among
    the rows being written in this same flush."""
    model = type(obj)
    parent_id = getattr(obj, parent_column) if parent_column else None
    query = select(model.slug).where(model.slug.is_not(None))
    if parent_column:
        query = query.where(getattr(model, parent_column) == parent_id)
    if obj.id is not None:
        query = query.where(model.id != obj.id)
    with session.no_autoflush:
        taken = set(session.scalars(query))
    taken |= pending.setdefault((model, parent_id), set())
    if model is Course:
        taken |= RESERVED_COURSE_SLUGS
    elif model is Assessment:
        taken |= RESERVED_ASSESSMENT_SLUGS
    return taken


def _assign(session: Session, obj, pending: dict) -> None:
    source, parent_column, fallback, _ = _RULES[type(obj)]
    taken = _taken_slugs(session, obj, parent_column, pending)
    obj.slug = unique_slug(slugify(source(obj), fallback), taken)
    parent_id = getattr(obj, parent_column) if parent_column else None
    pending[(type(obj), parent_id)].add(obj.slug)


def _source_changed(obj) -> bool:
    return any(
        attributes.get_history(obj, field).has_changes() for field in _RULES[type(obj)][3]
    )


@event.listens_for(Session, "before_flush")
def assign_slugs(session: Session, flush_context, instances) -> None:
    pending: dict = {}
    for obj in list(session.new):
        if type(obj) in _RULES and not obj.slug:
            _assign(session, obj, pending)
    for obj in list(session.dirty):
        if type(obj) in _RULES and _source_changed(obj):
            source, _, fallback, _ = _RULES[type(obj)]
            # Keep the slug when the rename does not change what it is built from
            base = slugify(source(obj), fallback)
            if obj.slug != base and not re.fullmatch(re.escape(base) + r"-\d+", obj.slug or ""):
                _assign(session, obj, pending)
        elif type(obj) is Course and attributes.get_history(obj, "owner_id").has_changes():
            # Handed to another owner: keep the slug unless that owner already uses it
            if obj.slug in _taken_slugs(session, obj, "owner_id", pending):
                _assign(session, obj, pending)
            else:
                pending[(Course, obj.owner_id)].add(obj.slug)
