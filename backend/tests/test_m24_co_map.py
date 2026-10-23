"""M2.4: the course policy's "Assessments and Mapping to Course Outcomes"
table (CO x assessment, §4.4).

Read without an LLM from the tables the PDF step already returns (Y / ✓
ticks, either orientation, "CT-1" = "Class Test 1"); stored as
course_policies.assessment_co_map; no-paper cards test the COs it ticks
(else all COs); a card with verified marks or results is left alone and
named in a warning; the QP review warns about a CO the table does not tick
for the card; the review edits it with PUT …/assessment-co-map.

The synthetic CP (tests/fixtures) has CO1, CO2 and the scheme Class Test
(two tests: Class Test 1, Class Test 2), Mini Project, Lab Exam + Viva,
ICA (total) and TEE.
"""

import io
import uuid
import os
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import Assessment, AuditLog  # noqa: E402
from modules.cp.assessment_co_map import (  # noqa: E402
    build_assessment_co_map, component_key, match_name, read_assessment_co_table,
)
from tests.conftest import finish_cp_upload, finish_job, make_class, make_user, set_review  # noqa: E402

API = "/api/v1"

# COs as rows, ticks "Y", a group header row above the names (the DM course policy's shape)
TABLE_Y = [
    ["", "Internal Continuous Assessment (ICA)", None, None, None, "Term End Examination (TEE)"],
    ["Course\nOutcomes", "CT-1", "CT-2", "Mini\nProject", "Lab Exam", "TEE"],
    ["CO-1", "Y", "", "Y", "Y", "Y"],
    ["CO-2", "", "Y", "", "Y", "Y"],
]
# Components as rows, ticks "✓" / "✔"; no Lab Exam row; a Quiz the scheme does not have
TABLE_TICK = [
    ["Assessment", "CO1", "CO2"],
    ["Class Test-1", "✓", ""],
    ["Class Test-2", "", "✔"],
    ["Mini Project", "✓", ""],
    ["Quiz", "✓", "✓"],
]
# A CO x PO grid with strengths: never read as the table
CO_PO = [["CO", "PO1", "PO2"], ["CO1", "3", "1"], ["CO2", "", "2"]]
SCHEME = [
    {"assessment_type": "Class Test", "weightage": "20 Marks", "rules": "Two tests conducted for 10 marks each"},
    {"assessment_type": "Mini Project", "weightage": "15 Marks", "rules": ""},
    {"assessment_type": "Lab Exam + Viva", "weightage": "5 Marks", "rules": ""},
    {"assessment_type": "ICA (Internal Continuous Assessment)", "weightage": "50 Marks", "rules": ""},
    {"assessment_type": "TEE", "weightage": "100 Marks (scaled down to 50)", "rules": ""},
]


def _extracted(*tables) -> dict:
    return {"raw_text": "Synthetic course policy text", "pages": [], "tables": [{"page": 9, "tables": list(tables)}]}


def _upload_cp(client: TestClient, class_id, *tables) -> dict:
    with patch("modules.cp.cp_service.extract_cp", return_value=_extracted(*tables)):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        return finish_cp_upload(client, client.post(f"{API}/classes/{class_id}/course-policy", files=files))


def _cards(client: TestClient, class_id) -> dict[str, list[str]]:
    return {a["name"]: a["co_codes"] for a in client.get(f"{API}/classes/{class_id}/assessments").json()}


def _warnings(client: TestClient, policy_id, code: str) -> list[str]:
    report = client.get(f"{API}/course-policies/{policy_id}/validate").json()
    return [w["message"] for w in report["warnings"] if w["code"] == code]


def _map(client: TestClient, policy_id) -> list[dict]:
    return client.get(f"{API}/course-policies/{policy_id}").json()["assessment_co_map"]


# ══════════════════════════════════════════════════════════════════════════════
# Reading the table (pure)
# ══════════════════════════════════════════════════════════════════════════════

def test_reads_cos_as_rows_with_y_ticks():
    rows = read_assessment_co_table([{"page": 9, "tables": [CO_PO, TABLE_Y]}])
    assert [(r["component"], r["co_numbers"], r["page"]) for r in rows] == [
        ("CT-1", [1], 9), ("CT-2", [2], 9), ("Mini Project", [1], 9), ("Lab Exam", [1, 2], 9), ("TEE", [1, 2], 9),
    ]


def test_reads_components_as_rows_with_check_marks():
    rows = read_assessment_co_table([{"page": 4, "tables": [TABLE_TICK]}])
    assert [(r["component"], r["co_numbers"]) for r in rows] == [
        ("Class Test-1", [1]), ("Class Test-2", [2]), ("Mini Project", [1]), ("Quiz", [1, 2]),
    ]


def test_no_table_reads_as_none():
    assert read_assessment_co_table([{"page": 1, "tables": [CO_PO]}]) is None
    assert read_assessment_co_table([]) is None


def test_names_match_loosely():
    assert component_key("CT-1") == component_key("Class Test 1") == component_key("class test1")
    assert match_name("CT1", ["Class Test 1", "Class Test 2"]) == 0
    assert match_name("Tutorials", ["Tutorial", "Class Participation"]) == 0
    assert match_name("Presentation", ["Class Test 1", "Case Study Presentation"]) == 1
    assert match_name("Quiz", ["Class Test 1", "Mini Project"]) is None


def test_rows_are_matched_to_cards_and_the_tee():
    rows = read_assessment_co_table([{"page": 9, "tables": [TABLE_Y]}])
    entries = {e["component"]: e for e in build_assessment_co_map(rows, SCHEME, ["CO1", "CO2"])}
    assert (entries["CT-1"]["scheme_index"], entries["CT-1"]["card"]) == (0, "Class Test 1")
    assert (entries["CT-2"]["scheme_index"], entries["CT-2"]["card"]) == (0, "Class Test 2")
    assert entries["Lab Exam"]["card"] == "Lab Exam + Viva"
    assert (entries["TEE"]["scheme_index"], entries["TEE"]["card"]) == (4, None)
    assert entries["Mini Project"]["co_codes"] == ["CO1"]
    assert entries["Mini Project"]["provenance"] == {"method": "table", "page": 9}


# ══════════════════════════════════════════════════════════════════════════════
# Upload: stored, and the no-paper cards follow
# ══════════════════════════════════════════════════════════════════════════════

def test_upload_stores_the_map_and_no_paper_cards_follow(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    stored = {e["component"]: e for e in _map(client, policy["id"])}
    assert stored["CT-1"]["co_codes"] == ["CO1"] and stored["CT-1"]["card"] == "Class Test 1"
    assert stored["Mini Project"]["provenance"]["method"] == "table"
    cards = _cards(client, cls.id)
    assert cards["Mini Project"] == ["CO1"]
    assert cards["Lab Exam + Viva"] == ["CO1", "CO2"]
    # The grid's rows: the cards the scheme makes (TEE and ICA make none)
    read = client.get(f"{API}/course-policies/{policy['id']}").json()
    assert [c["name"] for c in read["assessment_cards"]] == [
        "Class Test 1", "Class Test 2", "Mini Project", "Lab Exam + Viva",
    ]
    assert _warnings(client, policy["id"], "ASSESSMENT_NOT_IN_CO_MAP") == []


def test_no_table_stores_null_and_cards_test_all_cos(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    assert _map(client, policy["id"]) is None
    assert _cards(client, cls.id)["Mini Project"] == ["CO1", "CO2"]
    # No table, nothing to compare: no table warnings
    assert _warnings(client, policy["id"], "ASSESSMENT_NOT_IN_CO_MAP") == []


def test_scheme_and_table_warnings(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_TICK)["course_policy"]
    assert _warnings(client, policy["id"], "ASSESSMENT_NOT_IN_CO_MAP") == [
        'Lab Exam + Viva has no row in the "Assessments and Mapping to Course Outcomes" table; '
        "it tests all COs until you tick its COs.",
    ]
    assert _warnings(client, policy["id"], "CO_MAP_ROW_UNMATCHED") == [
        '"Quiz" in the "Assessments and Mapping to Course Outcomes" table matches no assessment of the scheme.',
    ]


# ══════════════════════════════════════════════════════════════════════════════
# PUT …/assessment-co-map
# ══════════════════════════════════════════════════════════════════════════════

def _entries_with(entries: list[dict], card: str, codes: list[str]) -> list[dict]:
    return [
        {**{k: e[k] for k in ("component", "scheme_index", "card")}, "co_codes": codes if e["card"] == card else e["co_codes"]}
        for e in entries
    ]


def test_put_edits_the_map_and_the_cards_follow(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    url = f"{API}/course-policies/{policy['id']}/assessment-co-map"
    body = {"entries": _entries_with(_map(client, policy["id"]), "Mini Project", ["CO2"])}
    saved = client.put(url, json=body)
    assert saved.status_code == 200, saved.text
    mini = next(e for e in saved.json()["assessment_co_map"] if e["card"] == "Mini Project")
    assert mini["co_codes"] == ["CO2"]
    assert mini["provenance"]["method"] == "manual" and mini["provenance"]["page"] == 9
    assert _cards(client, cls.id)["Mini Project"] == ["CO2"]

    db_session.expire_all()
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "cp.edit", AuditLog.entity_id == uuid.UUID(policy["id"]))
        .order_by(AuditLog.occurred_at.desc())
    ).first()
    assert entry.summary == "Set the COs tested by each assessment (5 rows)"
    assert entry.after["co_codes"]["Mini Project"] == ["CO2"] and entry.before["co_codes"]["Mini Project"] == ["CO1"]
    assert entry.after["cards_cos_updated"] == ["Mini Project"]

    # Not a CO of this course policy -> 422
    bad = client.put(url, json={"entries": _entries_with(_map(client, policy["id"]), "Mini Project", ["CO9"])})
    assert bad.status_code == 422


def test_put_starts_a_map_when_there_was_no_table(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    url = f"{API}/course-policies/{policy['id']}/assessment-co-map"
    rows = [
        {"component": "Class Test 1", "scheme_index": 0, "card": "Class Test 1", "co_codes": ["CO1"]},
        {"component": "Mini Project", "scheme_index": 1, "card": "Mini Project", "co_codes": ["CO1"]},
    ]
    saved = client.put(url, json={"entries": rows})
    assert saved.status_code == 200, saved.text
    assert {e["card"]: e["provenance"]["method"] for e in saved.json()["assessment_co_map"]} == {
        "Class Test 1": "manual", "Mini Project": "manual",
    }
    assert _cards(client, cls.id)["Mini Project"] == ["CO1"]


def test_put_is_locked_when_verified_and_404_for_other_faculty(client: TestClient, client_for, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    url = f"{API}/course-policies/{policy['id']}/assessment-co-map"
    body = {"entries": _entries_with(_map(client, policy["id"]), "Mini Project", ["CO2"])}
    stranger = client_for(make_user(db_session, full_name="Other Teacher"))
    assert stranger.put(url, json=body).status_code == 404
    set_review(db_session, class_id=cls.id, cp=True)
    assert client.put(url, json=body).status_code == 409


def test_a_card_with_verified_marks_is_left_alone_and_named(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    mini = db_session.scalar(select(Assessment).where(Assessment.class_id == cls.id, Assessment.name == "Mini Project"))
    mini.marks_review_status = "APPROVED"
    db_session.commit()
    url = f"{API}/course-policies/{policy['id']}/assessment-co-map"
    saved = client.put(url, json={"entries": _entries_with(_map(client, policy["id"]), "Mini Project", ["CO2"])})
    assert saved.status_code == 200
    assert _cards(client, cls.id)["Mini Project"] == ["CO1"]
    assert _warnings(client, policy["id"], "CO_MAP_NOT_APPLIED") == [
        'Mini Project has verified marks or results, so its COs were not changed to CO2 from the '
        '"Assessments and Mapping to Course Outcomes" table. Change them on the card if needed.',
    ]


def test_verifying_the_course_policy_reapplies_the_map(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    mini = next(a for a in client.get(f"{API}/classes/{cls.id}/assessments").json() if a["name"] == "Mini Project")
    co2 = next(c["id"] for c in policy["course_outcomes"] if c["code"] == "CO2")
    assert client.patch(f"{API}/assessments/{mini['id']}", json={"co_ids": [co2]}).status_code == 200
    assert _cards(client, cls.id)["Mini Project"] == ["CO2"]
    assert client.post(f"{API}/course-policies/{policy['id']}/approve").status_code == 200
    assert _cards(client, cls.id)["Mini Project"] == ["CO1"]


# ══════════════════════════════════════════════════════════════════════════════
# QP review: CO_NOT_IN_ASSESSMENT_MAP
# ══════════════════════════════════════════════════════════════════════════════

def _qp_warnings(client: TestClient, aid) -> list[str]:
    report = client.get(f"{API}/assessments/{aid}/questions/validate").json()
    return [w["message"] for w in report["warnings"] if w["code"] == "CO_NOT_IN_ASSESSMENT_MAP"]


def test_qp_warning_for_a_co_the_table_does_not_tick(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id, TABLE_Y)["course_policy"]
    ct1 = db_session.scalar(select(Assessment).where(Assessment.class_id == cls.id, Assessment.name == "Class Test 1"))
    set_review(db_session, class_id=cls.id, cp=True)
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        job = finish_job(client, client.post(
            f"{API}/assessments/{ct1.id}/questions", files=files,
            params={"course_policy_id": policy["id"], "replace": "false"},
        ))
    assert job["status"] == "succeeded", job
    # The synthetic QP: Q1 CO1, Q2 CO2; the table maps CT-1 to CO1 only
    assert _qp_warnings(client, ct1.id) == ["Q2 is tagged CO2, but the course policy maps CT-1 to CO1 only."]

    # Tick CO2 for CT-1 too: no warning
    set_review(db_session, class_id=cls.id, cp=False)
    url = f"{API}/course-policies/{policy['id']}/assessment-co-map"
    assert client.put(url, json={"entries": _entries_with(_map(client, policy["id"]), "Class Test 1", ["CO1", "CO2"])}).status_code == 200
    assert _qp_warnings(client, ct1.id) == []


def test_no_qp_warning_without_a_table_row(client: TestClient, db_session: Session):
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    ct1 = db_session.scalar(select(Assessment).where(Assessment.class_id == cls.id, Assessment.name == "Class Test 1"))
    set_review(db_session, class_id=cls.id, cp=True)
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        finish_job(client, client.post(
            f"{API}/assessments/{ct1.id}/questions", files=files,
            params={"course_policy_id": policy["id"], "replace": "false"},
        ))
    assert _qp_warnings(client, ct1.id) == []
