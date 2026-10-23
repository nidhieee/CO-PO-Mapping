"""T4.1: attainment engine v2 (the DLD template method) and the live class
CO / PO / PSO attainment (DEC-84–DEC-90); T4.1b: every course policy scheme
row makes a card except the term-end exam (TEE), which is left out
everywhere, and marks-only cards test all the CP's COs by default
(DEC-91–DEC-93)."""

import os
import sys
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (  # noqa: E402
    Assessment, AttainmentCalculation, COAttainment, COPOMapping, MarksUpload, ProgramOutcome,
    ProgramSpecificOutcome, Question, QuestionCOMapping,
)
from modules.attainment import engine  # noqa: E402
from modules.attainment.engine import EngineQuestion  # noqa: E402
from tests.conftest import fill_template, make_assessment, make_user, set_review  # noqa: E402
from tests.test_t32_marks_template import _download, _post, _row, ws  # noqa: E402,F401

API = "/api/v1"
D = Decimal


def _close(value, expected) -> bool:
    return value is not None and abs(float(value) - float(expected)) < 1e-9


# ══════════════════════════════════════════════════════════════════════════════
# 1. The engine (pure)
# ══════════════════════════════════════════════════════════════════════════════

def test_threshold_is_exactly_40_percent_of_the_max():
    q = EngineQuestion(id="q", max_marks=D("5"), co_ids=("CO1",))
    result = engine.question_result(q, [D("2"), D("1.99"), D("2.0"), D("5")])
    assert result.threshold_marks == D("2.00")
    assert (result.attempted, result.attained) == (4, 3)
    assert result.percentage == D(75)


def test_blank_and_absent_are_left_out_and_no_attempt_has_no_value():
    q = EngineQuestion(id="q", max_marks=D("10"), co_ids=("CO1",))
    result = engine.question_result(q, [None, D("4"), None, D("3")])
    assert (result.attempted, result.attained, result.percentage) == (2, 1, D(50))
    nobody = engine.question_result(q, [None, None])
    assert (nobody.attempted, nobody.percentage) == (0, None)


def test_assessment_co_is_the_simple_average_and_a_two_co_question_counts_for_both():
    questions = [
        EngineQuestion(id="a", max_marks=D(2), co_ids=("CO1",)),
        EngineQuestion(id="b", max_marks=D(2), co_ids=("CO1", "CO2")),
        EngineQuestion(id="c", max_marks=D(2), co_ids=("CO2",)),
        EngineQuestion(id="d", max_marks=D(2), co_ids=("CO2",)),   # nobody attempted it
    ]
    marks = {"a": [D(2), D(0)], "b": [D(2), D(2)], "c": [D(0), D(0), D(2)], "d": [None]}
    results = engine.question_results(questions, marks)
    assert [r.percentage for r in results] == [D(50), D(100), D(100) / 3, None]
    co = engine.assessment_co_percentages(questions, results)
    assert co["CO1"] == D(75)                                   # (50 + 100) / 2
    assert _close(co["CO2"], (100 + 100 / 3) / 2)              # d left out
    # A CO whose only question nobody attempted has no value
    only_d = engine.assessment_co_percentages(questions[3:], results[3:])
    assert only_d == {}


def test_class_co_is_weighted_by_the_assessment_weights():
    out = engine.class_co_percentages(
        ["CO1", "CO2", "CO3"],
        [("MT1", D(20), {"CO1": D(80), "CO2": D(50)}), ("Project", D(30), {"CO1": D(60)})],
    )
    assert out["CO1"].percentage == D(68)                       # (80*20 + 60*30) / 50
    assert [(c.key, c.weight) for c in out["CO1"].contributions] == [("MT1", D(20)), ("Project", D(30))]
    assert out["CO2"].percentage == D(50) and len(out["CO2"].contributions) == 1
    assert out["CO3"].percentage is None and out["CO3"].contributions == []


def test_po_is_weighted_by_mapping_strength():
    co = {"CO1": D(90), "CO2": D(50), "CO3": None}
    mappings = [("CO1", "PO1", 3), ("CO2", "PO1", 1), ("CO3", "PO3", 2), ("CO2", "PO3", 2)]
    out = engine.outcome_percentages(co, mappings, ["PO1", "PO2", "PO3"])
    assert out["PO1"] == D(80)          # (3*90 + 1*50) / 4
    assert out["PO2"] is None           # unmapped
    assert out["PO3"] == D(50)          # CO3 has no value: left out


# ══════════════════════════════════════════════════════════════════════════════
# 2. Generate (stored per assessment)
# ══════════════════════════════════════════════════════════════════════════════

# Leaves: Q1(a) 2 CO1, Q1(b)(i) 1.5 CO2, Q1(b)(ii) 1.5 CO1, Q2 5 CO2, Q3(a) 2.5 CO1,
# Q3(b) 2.5 CO2, Q4 5 CO1 (+ CO2 added below); Q2–Q4: any 2
ROWS = [
    _row("60001", "1", "Asha", 0.8, 0.5, "AB", 5, 1, None, None),     # 0.8 = exactly 40% of 2
    _row("60002", "2", "Bala", 0.79, 1.5, 1.5, None, None, None, 4),
    _row("60003", "3", "Chen", 2, None, None, None, None, None, 1),
]
# Attempts per top-level question (engine v3, M2.3c): compulsory Q1 is
# attempted by all three, its blanks (and Asha's partial AB) count as 0;
# optional Q2 / Q3 / Q4 only by who wrote in them (Asha's blank Q3(b) is 0).
# Question %: Q1(a) 2/3, Q1(b)(i) 1/3, Q1(b)(ii) 1/3, Q2 1/1, Q3(a) 1/1,
# Q3(b) 0/1, Q4 1/2
EXPECTED_Q = {
    "Q1(a)": (3, 2, 200 / 3), "Q1(b)(i)": (3, 1, 100 / 3), "Q1(b)(ii)": (3, 1, 100 / 3), "Q2": (1, 1, 100),
    "Q3(a)": (1, 1, 100), "Q3(b)": (1, 0, 0), "Q4": (2, 1, 50),
}
CO1 = (200 / 3 + 100 / 3 + 100 + 50) / 4      # Q1(a), Q1(b)(ii), Q3(a), Q4 = 62.5
CO2 = (100 / 3 + 100 + 0 + 50) / 4            # Q1(b)(i), Q2, Q3(b), Q4


def _upload(client, db_session, aid, rows) -> str:
    saved = _post(client, aid, fill_template(_download(client, aid), rows), dry_run=False)
    assert saved.status_code == 201, saved.text
    set_review(db_session, assessment_id=aid, marks=True)
    return saved.json()["marks_upload"]["id"]


def _generate(client, aid, upload_id):
    return client.post(f"{API}/assessments/{aid}/attainment-calculations", json={"marks_upload_id": upload_id})


@pytest.fixture
def generated(client: TestClient, db_session: Session, ws):
    q4 = db_session.scalar(select(Question).where(Question.assessment_id == ws.assessment.id, Question.question_no == "Q4"))
    db_session.add(QuestionCOMapping(question_id=q4.id, co_id=ws.cos["CO2"].id, class_id=ws.cls.id))
    db_session.commit()
    upload_id = _upload(client, db_session, ws.aid, ROWS)
    response = _generate(client, ws.aid, upload_id)
    assert response.status_code == 201, response.text
    ws.upload_id = upload_id
    return ws, response.json()


def test_generate_stores_question_and_co_percentages(generated):
    ws, calc = generated
    assert calc["calculation_version"] == "v4-dld" and calc["threshold"] == 40
    by_q: dict = {}
    for row in calc["question_attainments"]:
        by_q.setdefault(row["question_no"], []).append(row)
    # Parent questions (Q1, Q1(b), Q3) are not scored: only the leaves
    assert set(by_q) == set(EXPECTED_Q)
    for no, (attempted, attained, pct) in EXPECTED_Q.items():
        for row in by_q[no]:
            assert (row["valid_student_count"], row["students_above_threshold"]) == (attempted, attained), no
            assert (row["attainment_percentage"] is None) if pct is None else _close(row["attainment_percentage"], pct)
    # Q4 has two COs: one row for each, same numbers
    assert sorted(r["co_code"] for r in by_q["Q4"]) == ["CO1", "CO2"]
    cos = {c["co_code"]: c["attainment_percentage"] for c in calc["co_attainments"]}
    assert _close(cos["CO1"], CO1) and _close(cos["CO2"], CO2)


def test_full_precision_is_stored(db_session: Session, generated):
    ws, calc = generated
    row = db_session.scalar(select(COAttainment).where(COAttainment.calculation_id == uuid.UUID(calc["id"]),
                                                       COAttainment.co_id == ws.cos["CO2"].id))
    assert str(row.attainment_percentage).startswith("45.83333333")


def test_generate_again_replaces_the_calculation(client: TestClient, db_session: Session, generated):
    ws, calc = generated
    again = _generate(client, ws.aid, ws.upload_id)
    assert again.status_code == 201
    ids = list(db_session.scalars(select(AttainmentCalculation.id).where(AttainmentCalculation.assessment_id == ws.assessment.id)))
    assert ids == [uuid.UUID(again.json()["id"])]


# ── Marks-only ──────────────────────────────────────────────────────────────

def _project(db_session: Session, ws, name="Mini Project", total=20, type="Project") -> Assessment:
    project = make_assessment(db_session, class_id=ws.cls.id, name=name, type=type, total_marks=total)
    db_session.commit()
    return project


def test_marks_only_tests_all_cos_by_default_and_generates_without_a_gate(client: TestClient, db_session: Session, ws):
    created = client.post(f"{API}/classes/{ws.cls.id}/assessments",
                          json={"name": "Mini Project", "type": "Project", "total_marks": 20})
    assert created.status_code == 201, created.text
    assert created.json()["co_codes"] == ["CO1", "CO2"]
    pid = created.json()["id"]
    upload_id = _upload(client, db_session, pid, [
        ["60001", "1", "Asha", 8], ["60002", "2", "Bala", 7.9], ["60003", "3", "Chen", "AB"],
    ])
    calc = _generate(client, pid, upload_id)
    assert calc.status_code == 201, calc.text
    body = calc.json()
    assert sorted((r["co_code"], r["valid_student_count"], r["students_above_threshold"])
                  for r in body["question_attainments"]) == [("CO1", 2, 1), ("CO2", 2, 1)]
    assert sorted((c["co_code"], c["attainment_percentage"]) for c in body["co_attainments"]) == [("CO1", 50), ("CO2", 50)]

    # Editable later from the card: a change drops the result (it was worked out for the old COs)
    saved = client.patch(f"{API}/assessments/{pid}", json={"co_ids": [str(ws.cos["CO2"].id)]})
    assert saved.status_code == 200 and saved.json()["co_codes"] == ["CO2"]
    db_session.expire_all()
    assert db_session.scalar(select(AttainmentCalculation).where(AttainmentCalculation.assessment_id == uuid.UUID(pid))) is None
    again = _generate(client, pid, upload_id).json()
    assert [c["co_code"] for c in again["co_attainments"]] == ["CO2"]


def test_a_marks_only_card_with_no_cos_stored_gets_them_at_generate(client: TestClient, db_session: Session, ws):
    project = _project(db_session, ws)   # made outside the API: nothing stored
    upload_id = _upload(client, db_session, str(project.id), [["60001", "1", "Asha", 20]])
    calc = _generate(client, str(project.id), upload_id)
    assert calc.status_code == 201, calc.text
    assert sorted(c["co_code"] for c in calc.json()["co_attainments"]) == ["CO1", "CO2"]


def test_a_new_co_joins_cards_still_testing_every_co(client: TestClient, db_session: Session, ws):
    default = client.post(f"{API}/classes/{ws.cls.id}/assessments", json={"name": "Lab", "type": "Lab Exam", "total_marks": 10}).json()
    chosen = client.post(f"{API}/classes/{ws.cls.id}/assessments", json={"name": "Viva", "type": "Lab Exam", "total_marks": 10}).json()
    client.patch(f"{API}/assessments/{chosen['id']}", json={"co_ids": [str(ws.cos["CO1"].id)]})
    ws.policy.review_status = "DRAFT"
    db_session.commit()
    added = client.post(f"{API}/course-policies/{ws.policy.id}/course-outcomes", json={"code": "CO3", "description": "New"})
    assert added.status_code == 201, added.text
    assert client.get(f"{API}/assessments/{default['id']}").json()["co_codes"] == ["CO1", "CO2", "CO3"]
    assert client.get(f"{API}/assessments/{chosen['id']}").json()["co_codes"] == ["CO1"]


def test_cos_tested_only_for_marks_only_and_only_the_cps_cos(client: TestClient, db_session: Session, ws):
    project = _project(db_session, ws)
    wrong_kind = client.patch(f"{API}/assessments/{ws.aid}", json={"co_ids": [str(ws.cos["CO1"].id)]})
    assert wrong_kind.status_code == 422
    stranger = client.patch(f"{API}/assessments/{project.id}", json={"co_ids": [str(uuid.uuid4())]})
    assert stranger.status_code == 422
    assert stranger.json()["error"]["message"] == "Choose COs of this class's course policy."
    none = client.patch(f"{API}/assessments/{project.id}", json={"co_ids": []})
    assert none.status_code == 422 and none.json()["error"]["message"] == "Choose at least one CO."


# ══════════════════════════════════════════════════════════════════════════════
# 3. Class attainment
# ══════════════════════════════════════════════════════════════════════════════

def _class(client: TestClient, ws):
    response = client.get(f"{API}/classes/{ws.cls.id}/attainment")
    assert response.status_code == 200, response.text
    return response.json()


def _cos(body) -> dict:
    return {c["code"]: c for c in body["course_outcomes"]}


def test_empty_class_attainment(client: TestClient, ws):
    body = _class(client, ws)
    assert (body["assessments_counted"], body["assessments_total"]) == (0, 1)
    assert all(c["percentage"] is None and c["contributions"] == [] for c in body["course_outcomes"])


def test_class_co_weighted_by_scheme_marks_and_po_by_strength(client: TestClient, db_session: Session, generated):
    ws, _ = generated
    # The project came from the CP scheme, scaled to 10 marks: weight 10; MT 1 is manual: its max 15
    project = _project(db_session, ws)
    ws.policy.raw_extraction = {"auto_assessments": {str(project.id): {"name": project.name, "scaled_marks": "10"}}}
    po1, po2 = (ProgramOutcome(course_policy_id=ws.policy.id, code=c, description=c) for c in ("PO1", "PO2"))
    pso1 = ProgramSpecificOutcome(course_policy_id=ws.policy.id, code="PSO1", description="PSO1")
    db_session.add_all([po1, po2, pso1])
    db_session.flush()
    db_session.add_all([
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO1"].id, po_id=po1.id, strength=3),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, po_id=po1.id, strength=1),
        COPOMapping(course_policy_id=ws.policy.id, co_id=ws.cos["CO2"].id, pso_id=pso1.id, strength=2),
    ])
    db_session.commit()
    assert client.patch(f"{API}/assessments/{project.id}", json={"co_ids": [str(ws.cos["CO2"].id)]}).status_code == 200
    upload_id = _upload(client, db_session, str(project.id), [["60001", "1", "Asha", 20], ["60002", "2", "Bala", 1]])
    assert _generate(client, str(project.id), upload_id).status_code == 201

    body = _class(client, ws)
    assert (body["assessments_counted"], body["assessments_total"]) == (2, 2)
    cos = _cos(body)
    assert _close(cos["CO1"]["percentage"], CO1) and cos["CO1"]["assessment_count"] == 1
    assert _close(cos["CO2"]["percentage"], (CO2 * 15 + 50 * 10) / 25)
    contributions = {c["name"]: c for c in cos["CO2"]["contributions"]}
    assert (contributions["MT 1"]["weight"], contributions["MT 1"]["weight_source"]) == (15, "max_marks")
    assert (contributions["Mini Project"]["weight"], contributions["Mini Project"]["weight_source"]) == (10, "course_policy")
    assert contributions["Mini Project"]["percentage"] == 50

    class_co1, class_co2 = float(cos["CO1"]["percentage"]), float(cos["CO2"]["percentage"])
    pos = {p["code"]: p["percentage"] for p in body["program_outcomes"]}
    assert _close(pos["PO1"], (3 * class_co1 + class_co2) / 4)
    assert pos["PO2"] is None
    assert _close(body["program_specific_outcomes"][0]["percentage"], class_co2)


def _calc_row(db_session: Session, ws, card, co_pct: dict) -> None:
    upload = MarksUpload(assessment_id=card.id, class_id=ws.cls.id, status="VALIDATED")
    db_session.add(upload)
    db_session.flush()
    calc = AttainmentCalculation(assessment_id=card.id, marks_upload_id=upload.id, calculation_version="v2-dld",
                                 threshold=40, status="COMPLETED")
    db_session.add(calc)
    db_session.flush()
    for co, pct in co_pct.items():
        db_session.add(COAttainment(calculation_id=calc.id, co_id=ws.cos[co].id, assessment_id=card.id,
                                    class_id=ws.cls.id, attainment_percentage=pct))


def test_class_attainment_counts_assessments_but_never_the_tee(client: TestClient, db_session: Session, generated):
    ws, _ = generated
    project = _project(db_session, ws, name="Mini Project", total=100, type="Project")
    _calc_row(db_session, ws, project, {"CO1": 0})
    for name, kind in (("Final Exam", "Final Exam"), ("End Term", "Mid-Term")):   # kept TEE cards with data
        _calc_row(db_session, ws, _project(db_session, ws, name=name, total=100, type=kind), {"CO1": 0})
    db_session.commit()
    body = _class(client, ws)
    assert (body["assessments_counted"], body["assessments_total"]) == (2, 2)
    assert {a["name"] for a in body["assessments"]} == {"MT 1", "Mini Project"}
    assert _close(_cos(body)["CO1"]["percentage"], CO1 * 15 / 115)   # Project 0% with weight 100



def test_tee_is_hidden_and_refused(client: TestClient, db_session: Session, ws):
    tee = _project(db_session, ws, name="Term End Examination (TEE)", total=100, type="Final Exam")
    db_session.add(Question(assessment_id=tee.id, class_id=ws.cls.id, question_no="Q1", max_marks=5))
    db_session.commit()
    listed = client.get(f"{API}/classes/{ws.cls.id}/assessments").json()
    assert "Term End Examination (TEE)" not in [a["name"] for a in listed]
    assert client.get(f"{API}/classes/{ws.cls.id}/assessments/by-slug/{tee.slug}").status_code == 404
    template = client.get(f"{API}/assessments/{tee.id}/marks-template.xlsx")
    assert template.status_code == 409 and "term-end exam" in template.json()["error"]["message"]
    assert _generate(client, str(tee.id), str(uuid.uuid4())).status_code == 409
    for body in ({"name": "End Term", "type": "Mid-Term"}, {"name": "Paper", "type": "Final Exam"}):
        refused = client.post(f"{API}/classes/{ws.cls.id}/assessments", json=body)
        assert refused.status_code == 422, body
    assert client.patch(f"{API}/assessments/{ws.aid}", json={"type": "Final Exam"}).status_code == 422


def test_class_attainment_follows_unlock_and_regenerate(client_for, client: TestClient, db_session: Session, generated):
    ws, _ = generated
    assert _class(client, ws)["assessments_counted"] == 1
    admin = client_for(make_user(db_session, role="ADMIN"))
    assert admin.post(f"{API}/assessments/{ws.aid}/marks/unlock").status_code == 200
    body = _class(client, ws)
    assert body["assessments_counted"] == 0 and _cos(body)["CO1"]["percentage"] is None

    # Correct Q4 for Chen (1 -> 5), verify again and Generate: the class follows
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    chen = next(s["id"] for s in grid["students"] if s["identifier"] == "60003")
    q4 = next(q["id"] for q in grid["questions"] if q["question_no"] == "Q4")
    edited = client.patch(f"{API}/assessments/{ws.aid}/marks/cells", json=[{"student_id": chen, "question_id": q4, "value": 5}])
    assert edited.status_code == 200, edited.text
    set_review(db_session, assessment_id=ws.aid, marks=True)
    assert _generate(client, ws.aid, ws.upload_id).status_code == 201
    co1 = (200 / 3 + 100 / 3 + 100 + 100) / 4  # Q4 now 2/2
    assert _close(_cos(_class(client, ws))["CO1"]["percentage"], co1)


def test_class_attainment_is_404_for_other_faculty(client_for, db_session: Session, ws):
    stranger = client_for(make_user(db_session, full_name="Other Teacher"))
    assert stranger.get(f"{API}/classes/{ws.cls.id}/attainment").status_code == 404
    admin = client_for(make_user(db_session, role="ADMIN"))
    assert admin.get(f"{API}/classes/{ws.cls.id}/attainment").status_code == 200


# ══════════════════════════════════════════════════════════════════════════════
# 4. TEE / ICA cards; import warnings after a correction
# ══════════════════════════════════════════════════════════════════════════════

def test_every_scheme_row_makes_a_card_except_the_tee(client: TestClient, db_session: Session, ws):
    ws.policy.assessment_scheme = [
        {"assessment_type": "Mini Project", "weightage": "15 Marks", "rules": ""},
        {"assessment_type": "TEE", "weightage": "100 marks scaled to 50", "rules": ""},
        {"assessment_type": "Term End Examination (TEE)", "weightage": "100 Marks", "rules": ""},
        {"assessment_type": "End Term", "weightage": "60 Marks", "rules": ""},
        {"assessment_type": "Final Exam", "weightage": "60 Marks", "rules": ""},
        {"assessment_type": "ICA (Internal Continuous Assessment)", "weightage": "50 Marks", "rules": ""},
    ]
    db_session.commit()
    created = client.post(f"{API}/classes/{ws.cls.id}/assessments/from-course-policy")
    assert created.status_code == 201, created.text
    cards = {a["name"]: a for a in created.json()["created"]}
    assert set(cards) == {"Mini Project"}
    # Marks-only cards test all the CP's COs by default
    assert all(c["co_codes"] == ["CO1", "CO2"] for c in cards.values())
    rows = client.get(f"{API}/course-policies/{ws.policy.id}").json()["assessment_scheme_rows"]
    assert [(r["cards"], r["in_attainment"]) for r in rows] == [
        (1, True), (0, False), (0, False), (0, False), (0, False), (0, True),
    ]


def test_import_warnings_are_worked_out_again_after_a_correction(client: TestClient, db_session: Session, ws):
    rows = [_row("60001", "1", "", 2, 1.5, 1.5, 5, 2.5, 2.5, 5)]   # blank name; 3 of Q2–Q4
    saved = _post(client, ws.aid, fill_template(_download(client, ws.aid), rows), dry_run=False)
    assert saved.status_code == 201, saved.text

    def warnings():
        db_session.expire_all()
        upload = db_session.scalar(select(MarksUpload).where(MarksUpload.assessment_id == ws.assessment.id))
        return upload.validation_result["Marks"]["warnings"]

    assert len(warnings()) == 2
    grid = client.get(f"{API}/assessments/{ws.aid}/marks").json()
    sid = grid["students"][0]["id"]
    q4 = next(q["id"] for q in grid["questions"] if q["question_no"] == "Q4")
    assert client.patch(f"{API}/assessments/{ws.aid}/marks/cells",
                        json=[{"student_id": sid, "question_id": q4, "value": None}]).status_code == 200
    assert warnings() == ["SAP 60001: the name is blank."]
    assert client.patch(f"{API}/assessments/{ws.aid}/students/{sid}", json={"name": "Asha"}).status_code == 200
    assert warnings() == []
