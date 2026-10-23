"""NEW-27: one deterministic order of a class's cards (services/card_order.py).

Found by CI: cards created in one transaction share Postgres now(), and the
name tie-break sorted by the database's collation ("MT 1" before "Mini
Project" under C, after it under en_US). The order is now: cards of the
course policy's scheme in scheme order (a split row's cards by name, 2
before 10), then cards added by hand by created_at, then name (in Python),
then id.
"""

import os
import sys
from datetime import timedelta
from types import SimpleNamespace
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import CoursePolicy  # noqa: E402
from services import card_order  # noqa: E402
from tests.conftest import make_assessment, make_class  # noqa: E402

API = "/api/v1"


def test_the_key_on_plain_values():
    t = card_order._EPOCH + timedelta(days=1)
    cards = [
        SimpleNamespace(id=UUID(int=5), name="By hand later", created_at=t + timedelta(seconds=5)),
        SimpleNamespace(id=UUID(int=4), name="By hand", created_at=t),
        SimpleNamespace(id=UUID(int=3), name="Class Test 10", created_at=t),
        SimpleNamespace(id=UUID(int=2), name="Class Test 2", created_at=t),
        SimpleNamespace(id=UUID(int=1), name="Zeta Quiz", created_at=t),
        SimpleNamespace(id=UUID(int=6), name="by hand", created_at=t),
    ]
    positions = {str(UUID(int=1)): 0, str(UUID(int=2)): 1, str(UUID(int=3)): 1}
    order = [c.name for c in sorted(cards, key=lambda c: card_order.card_sort_key(c, positions))]
    # Scheme first (Zeta before Class Tests: scheme order, not the name); 2 before 10;
    # then by hand by created_at; "By hand" / "by hand" (same time) by name, every time the same
    assert order == ["Zeta Quiz", "Class Test 2", "Class Test 10", "By hand", "by hand", "By hand later"]
    assert card_order.name_key("MT 1") > card_order.name_key("Mini Project")      # in Python, no collation


def test_cards_made_together_follow_the_scheme(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    # One transaction: every card gets the same created_at
    zeta = make_assessment(db_session, class_id=cls.id, name="Zeta Quiz", type="Quiz", total_marks=10)
    alpha = make_assessment(db_session, class_id=cls.id, name="Alpha Test", type="Mid-Term", total_marks=20)
    mt = make_assessment(db_session, class_id=cls.id, name="MT 1", type="Mid-Term", total_marks=15)
    mini = make_assessment(db_session, class_id=cls.id, name="Mini Project", type="Project", total_marks=20)
    db_session.add(CoursePolicy(
        class_id=cls.id, academic_year=cls.academic_year, course_name="Order", status="VALID",
        raw_extraction={"auto_assessments": {
            str(zeta.id): {"scheme_index": 0, "name": zeta.name},
            str(alpha.id): {"scheme_index": 1, "name": alpha.name},
        }},
    ))
    db_session.commit()
    for card in (zeta, alpha, mt, mini):
        db_session.refresh(card)
    assert len({c.created_at for c in (zeta, alpha, mt, mini)}) == 1

    expected = ["Zeta Quiz", "Alpha Test", "Mini Project", "MT 1"]
    for _ in range(3):
        assert [c.name for c in card_order.class_cards(db_session, cls.id)] == expected
    listed = client.get(f"{API}/classes/{cls.id}/assessments").json()
    assert [a["name"] for a in listed] == expected
    attainment = client.get(f"{API}/classes/{cls.id}/attainment")
    assert attainment.status_code == 200, attainment.text
    assert [a["name"] for a in attainment.json()["assessments"]] == expected
