"""The one order of a class's assessment cards (NEW-27), used everywhere
cards are listed: the class workbook (Details sheets, consolidated blocks,
ICA rows, charts), the class attainment API, the class report service,
scripts/verify_attainment.py and the class's assessment list API.

  1. Cards made from the course policy's assessment scheme, in scheme order
     (`scheme_index` in the policy's raw_extraction["auto_assessments"]);
     cards made from one split row ("Class Test 1 and 2") by name, numbers
     compared as numbers, so 1 comes before 2 (and 2 before 10).
  2. Then cards added by hand, by `created_at`.
  3. Ties broken by name (the same natural key, in Python — never the
     database's collation), then id.

Fully deterministic: cards created in one transaction share their
`created_at` (Postgres now()), and sorting names in the database depends on
its collation — both made the order differ between machines.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, CoursePolicy

AUTO_ASSESSMENTS_KEY = "auto_assessments"
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def name_key(name: Optional[str]) -> tuple:
    """"Class Test 2" < "Class Test 10"; case and spacing ignored, then the
    exact name, so equal-looking names still order the same every time."""
    text = (name or "").strip()
    parts = re.split(r"(\d+)", text.casefold())
    natural = tuple((0, int(p)) if p.isdigit() else (1, re.sub(r"\s+", " ", p)) for p in parts if p)
    return natural, text


def scheme_positions(policy: Optional[CoursePolicy]) -> dict[str, int]:
    """{card id: scheme_index} of the cards the course policy's scheme made."""
    info = ((policy.raw_extraction or {}).get(AUTO_ASSESSMENTS_KEY) or {}) if policy is not None else {}
    out = {}
    for card_id, meta in info.items():
        index = (meta or {}).get("scheme_index")
        if isinstance(index, int):
            out[str(card_id)] = index
    return out


def _created(card) -> datetime:
    value = getattr(card, "created_at", None)
    if value is None:
        return _EPOCH
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def card_sort_key(card, positions: dict[str, int]) -> tuple:
    """The sort key of one card (see the module docstring)."""
    index = positions.get(str(card.id))
    if index is not None:
        return (0, index, _EPOCH, name_key(card.name), str(card.id))
    return (1, 0, _created(card), name_key(card.name), str(card.id))


def latest_policy(db: Session, class_id: UUID) -> Optional[CoursePolicy]:
    return db.scalar(
        select(CoursePolicy).where(CoursePolicy.class_id == class_id)
        .order_by(CoursePolicy.created_at.desc(), CoursePolicy.id).limit(1)
    )


def order_cards(cards: Iterable, policy: Optional[CoursePolicy]) -> list:
    positions = scheme_positions(policy)
    return sorted(cards, key=lambda card: card_sort_key(card, positions))


def class_cards(db: Session, class_id: UUID) -> list[Assessment]:
    """Every card of the class, in the one order."""
    cards = db.scalars(select(Assessment).where(Assessment.class_id == class_id))
    return order_cards(cards, latest_policy(db, class_id))
