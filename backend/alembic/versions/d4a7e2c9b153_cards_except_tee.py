"""cards_except_tee

Revision ID: d4a7e2c9b153
Revises: c8f2a5e7d914
Create Date: 2026-10-16 21:00:00.000000

T4.1b (DEC-91–DEC-93). Data only, no schema change.

  1. ICA cards: every course policy scheme row makes its card again except
     the term-end exam (TEE). If an earlier T4.1 data step removed a
     scheme-made ICA card, it is made again for each class whose latest
     course policy scheme has it (and that has no card of that name and no
     record of one). Idempotent: nothing to do when none was removed.
  2. Marks-only assessments with no COs tested get all of their class's
     course policy COs (the default).
  3. TEE cards (type Final Exam, or named TEE / Term End / End Term / End
     Sem / Final Exam …): deleted when they have no question paper, marks,
     calculation or report (and taken out of the policy's
     `auto_assessments`); those with data are kept (hidden from the class,
     never in attainment) and listed in the output (class id, assessment
     id, name).

Downgrade does nothing: deleted TEE cards are not brought back and
recreated cards / default COs stay.
"""
import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# The scheme -> card rule and the slug rule as the app has them now
from models.slugs import RESERVED_ASSESSMENT_SLUGS, slugify, unique_slug
from modules.cp.assessment_scheme import MARKS_ONLY_TYPES, build_assessment_components, is_term_end


# revision identifiers, used by Alembic.
revision: str = "d4a7e2c9b153"
down_revision: Union[str, None] = "c8f2a5e7d914"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TAG = "[d4a7e2c9b153]"


def _latest_policies(bind) -> list:
    return bind.execute(sa.text("""
        SELECT DISTINCT ON (class_id) id, class_id, assessment_scheme, raw_extraction, created_at
        FROM course_policies ORDER BY class_id, created_at DESC
    """)).all()


def _set_auto(bind, policy_id, auto: dict) -> None:
    bind.execute(
        sa.text("""
            UPDATE course_policies
            SET raw_extraction = jsonb_set(COALESCE(raw_extraction, '{}'::jsonb), '{auto_assessments}',
                                           CAST(:auto AS jsonb))
            WHERE id = :id
        """),
        {"auto": json.dumps(auto), "id": policy_id},
    )


def upgrade() -> None:
    bind = op.get_bind()

    # ── 1. ICA cards removed by the earlier T4.1 step ──
    recreated = 0
    for policy in _latest_policies(bind):
        components, _ = build_assessment_components(policy.assessment_scheme)
        wanted = [c for c in components if c["type"] == "ICA"]
        if not wanted:
            continue
        raw = policy.raw_extraction if isinstance(policy.raw_extraction, dict) else {}
        auto = dict(raw.get("auto_assessments") or {}) if isinstance(raw.get("auto_assessments"), dict) else {}
        known = {str(v.get("name") or "").lower() for v in auto.values() if isinstance(v, dict)}
        cards = bind.execute(
            sa.text("SELECT lower(name) AS name, slug FROM assessments WHERE class_id = :c"), {"c": policy.class_id}
        ).all()
        names = {r.name for r in cards}
        made = 0
        slugs = {r.slug for r in cards} | set(RESERVED_ASSESSMENT_SLUGS)
        for component in wanted:
            if component["name"].lower() in names or component["name"].lower() in known:
                continue
            new_id = uuid.uuid4()
            slug = unique_slug(slugify(component["name"], "assessment"), slugs)
            slugs.add(slug)
            bind.execute(
                sa.text("""
                    INSERT INTO assessments (id, class_id, name, type, total_marks, date, status, slug,
                                             created_at, updated_at)
                    VALUES (:id, :class_id, :name, :type, :total, CAST(:date AS date), 'CREATED', :slug, now(), now())
                """),
                {"id": new_id, "class_id": policy.class_id, "name": component["name"], "type": component["type"],
                 "total": component["total_marks"], "slug": slug,
                 "date": (policy.created_at.date() if policy.created_at else None)},
            )
            scaled = component["scaled_marks"]
            auto[str(new_id)] = {
                "scheme_index": component.get("scheme_index"), "name": component["name"], "type": component["type"],
                "scaled_marks": str(scaled) if scaled is not None else None, "note": component["note"],
                "type_flagged": component["type_flagged"],
            }
            recreated += 1
            made += 1
            print(f"{_TAG}   ICA card made again: class {policy.class_id}: {component['name']!r}")
        if made:
            _set_auto(bind, policy.id, auto)
    print(f"{_TAG} ICA cards made again from the course policy: {recreated}")

    # ── 2. Marks-only assessments test all the CP's COs by default ──
    filled = bind.execute(
        sa.text("""
            WITH latest AS (
                SELECT DISTINCT ON (class_id) id, class_id FROM course_policies ORDER BY class_id, created_at DESC
            ), bare AS (
                SELECT a.id, a.class_id FROM assessments a
                WHERE a.type = ANY(:types)
                  AND NOT EXISTS (SELECT 1 FROM assessment_course_outcomes x WHERE x.assessment_id = a.id)
            )
            INSERT INTO assessment_course_outcomes (id, assessment_id, co_id, class_id, created_at)
            SELECT gen_random_uuid(), bare.id, co.id, bare.class_id, now()
            FROM bare JOIN latest ON latest.class_id = bare.class_id
            JOIN course_outcomes co ON co.course_policy_id = latest.id
            RETURNING assessment_id
        """),
        {"types": list(MARKS_ONLY_TYPES)},
    ).all()
    print(f"{_TAG} marks-only assessments given all their course policy COs: {len({r.assessment_id for r in filled})}")

    # ── 3. TEE cards ──
    rows = bind.execute(sa.text("""
        SELECT a.id, a.class_id, a.name, a.type,
               (EXISTS (SELECT 1 FROM questions q WHERE q.assessment_id = a.id)
                OR EXISTS (SELECT 1 FROM marks_uploads m WHERE m.assessment_id = a.id)
                OR EXISTS (SELECT 1 FROM attainment_calculations c WHERE c.assessment_id = a.id)
                OR EXISTS (SELECT 1 FROM reports r WHERE r.assessment_id = a.id)) AS has_data
        FROM assessments a ORDER BY a.class_id, a.name
    """)).all()
    tee = [r for r in rows if is_term_end(r.name, r.type)]
    deleted = [r for r in tee if not r.has_data]
    kept = [r for r in tee if r.has_data]
    for card in deleted:
        bind.execute(sa.text("DELETE FROM assessments WHERE id = :id"), {"id": card.id})
        bind.execute(
            sa.text("""
                UPDATE course_policies
                SET raw_extraction = jsonb_set(raw_extraction, '{auto_assessments}',
                                               (raw_extraction -> 'auto_assessments') - :key)
                WHERE class_id = :class_id AND jsonb_typeof(raw_extraction -> 'auto_assessments') = 'object'
            """),
            {"key": str(card.id), "class_id": card.class_id},
        )
    print(f"{_TAG} TEE cards deleted (no question paper or marks): {len(deleted)}")
    print(f"{_TAG} TEE cards kept because they have data (hidden, not in attainment): {len(kept)}")
    for card in kept:
        print(f"{_TAG}   class {card.class_id}: assessment {card.id} {card.name!r}")


def downgrade() -> None:
    pass
