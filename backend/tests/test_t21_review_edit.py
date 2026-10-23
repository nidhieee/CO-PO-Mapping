"""T2.1: review / edit APIs for course policies and question papers —
field-level edits, used-CO/PO/PSO delete refusal, optional groups,
validation, approve blocked by errors, provenance and audit entries. T2.2b: a verified CP is locked
(admin-only unlock) and its course name / code / abbreviation rename the
course. T2.3: a verified QP is locked too (admin-only unlock)."""

import io
import os
import sys
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from models import (
    Assessment,
    AuditLog,
    COPOMapping,
    CourseOutcome,
    CoursePolicy,
    ProgramOutcome,
    Question,
    QuestionGroup,
    User,
)
from tests.conftest import finish_cp_upload, finish_job, make_class, make_user, set_review, template_file

API = "/api/v1"
EXTRACTED_PLAIN = {"raw_text": "Synthetic course policy text", "pages": [], "tables": []}


def _upload_cp(client: TestClient, class_id) -> dict:
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_PLAIN):
        files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        response = client.post(f"{API}/classes/{class_id}/course-policy", files=files)
        return finish_cp_upload(client, response)


def _upload_qp(client: TestClient, assessment_id, course_policy_id) -> dict:
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        files = {"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
        params = {"course_policy_id": str(course_policy_id), "replace": "false"}
        response = client.post(f"{API}/assessments/{assessment_id}/questions", files=files, params=params)
        return finish_job(client, response)


@pytest.fixture
def ws(client: TestClient, db_session: Session):
    """A class with the synthetic CP (CO1, CO2; PO1, PO2; PSO1; CO1→PO1 = 3,
    CO1→PSO1 = 2, CO2→PO2 = 2) and the synthetic QP (Q1: 5 marks, CO1;
    Q2: 5 marks, CO2) on an assessment out of 10."""
    cls = make_class(db_session)
    policy = _upload_cp(client, cls.id)["course_policy"]
    assessment = (
        db_session.query(Assessment).filter(Assessment.class_id == cls.id).order_by(Assessment.name).first()
    )
    assessment.total_marks = Decimal("10")
    db_session.commit()
    # T2.4 gate: the QP is extracted against a verified CP; back to draft so the CP tests can edit it
    set_review(db_session, class_id=cls.id, cp=True)
    job = _upload_qp(client, assessment.id, policy["id"])
    set_review(db_session, class_id=cls.id, cp=False)
    assert job["status"] == "succeeded", job
    questions = {q["question_no"]: q for q in client.get(f"{API}/assessments/{assessment.id}/questions").json()}
    return SimpleNamespace(
        cls=cls, policy_id=policy["id"], assessment=assessment, aid=str(assessment.id),
        co={c["code"]: c["id"] for c in policy["course_outcomes"]},
        po={p["code"]: p["id"] for p in policy["program_outcomes"]},
        pso={p["code"]: p["id"] for p in policy["program_specific_outcomes"]},
        q={no: q["id"] for no, q in questions.items()},
    )


def _entries(db: Session, action: str, entity_id) -> list[AuditLog]:
    db.expire_all()
    return list(db.scalars(
        select(AuditLog)
        .where(AuditLog.action == action, AuditLog.entity_id == uuid.UUID(str(entity_id)))
        .order_by(AuditLog.occurred_at)
    ))


def _codes(items: list[dict]) -> list[str]:
    return [item["code"] for item in items]


# ══════════════════════════════════════════════════════════════════════════════
# 1. Course policy edits
# ══════════════════════════════════════════════════════════════════════════════

def test_patch_course_policy_details(client: TestClient, db_session: Session, ws):
    response = client.patch(f"{API}/course-policies/{ws.policy_id}", json={"course_code": "CS-202", "credits": 3})
    assert response.status_code == 200, response.text
    assert response.json()["course_code"] == "CS-202"
    assert response.json()["credits"] == 3

    entries = _entries(db_session, "cp.edit", ws.policy_id)
    assert len(entries) == 1
    assert entries[0].before == {"course_code": "CS101", "credits": 4}
    assert entries[0].after == {"course_code": "CS-202", "credits": 3}
    assert entries[0].class_id == ws.cls.id

    # The same values again: nothing changes, nothing is logged
    assert client.patch(f"{API}/course-policies/{ws.policy_id}", json={"course_code": "CS-202"}).status_code == 200
    assert len(_entries(db_session, "cp.edit", ws.policy_id)) == 1


def test_co_create_update_delete(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}/course-outcomes"

    created = client.post(base, json={"code": " co3 ", "description": "Evaluate designs"})
    assert created.status_code == 201, created.text
    co3 = created.json()
    assert (co3["code"], co3["display_order"]) == ("CO3", 2)
    row = db_session.get(CourseOutcome, uuid.UUID(co3["id"]))
    assert row.class_id == ws.cls.id
    assert row.provenance["method"] == "manual"
    assert row.provenance["original_value"] is None

    assert client.post(base, json={"code": "CO1", "description": "x"}).status_code == 409
    assert client.post(base, json={"code": "Outcome 4", "description": "x"}).status_code == 422
    assert client.patch(f"{base}/{co3['id']}", json={"code": "CO2"}).status_code == 409
    assert client.patch(f"{base}/{co3['id']}", json={"code": None}).status_code == 422

    edited = client.patch(f"{base}/{co3['id']}", json={"code": "CO4", "description": "Evaluate designs well"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["code"] == "CO4"

    assert client.delete(f"{base}/{co3['id']}").status_code == 204
    assert db_session.get(CourseOutcome, uuid.UUID(co3["id"])) is None
    assert client.delete(f"{base}/{co3['id']}").status_code == 404

    summaries = [e.summary for e in _entries(db_session, "cp.edit", ws.policy_id)]
    assert summaries == ["Added CO3", "Edited CO3 (code, description)", "Deleted CO4"]


def test_po_and_pso_create_update_delete(client: TestClient, db_session: Session, ws):
    pos = f"{API}/course-policies/{ws.policy_id}/program-outcomes"
    psos = f"{API}/course-policies/{ws.policy_id}/program-specific-outcomes"

    po3 = client.post(pos, json={"code": "PO3", "description": "Design solutions"})
    assert po3.status_code == 201, po3.text
    assert client.post(pos, json={"code": "po1"}).status_code == 409
    assert client.post(pos, json={"code": "PSO9"}).status_code == 422
    assert client.patch(f"{pos}/{po3.json()['id']}", json={"description": "Design and develop"}).json()["description"] == "Design and develop"
    assert client.delete(f"{pos}/{po3.json()['id']}").status_code == 204

    pso2 = client.post(psos, json={"code": "PSO2", "description": "Use modern tools"})
    assert pso2.status_code == 201, pso2.text
    assert client.post(psos, json={"code": "PSO1"}).status_code == 409
    assert client.delete(f"{psos}/{pso2.json()['id']}").status_code == 204

    # A CO id is not found under the PO list
    assert client.patch(f"{pos}/{ws.co['CO1']}", json={"description": "x"}).status_code == 404


def test_edited_outcome_is_manual_and_keeps_the_extracted_value(client: TestClient, db_session: Session, ws, default_user: User):
    base = f"{API}/course-policies/{ws.policy_id}/course-outcomes/{ws.co['CO1']}"
    extracted = db_session.get(CourseOutcome, uuid.UUID(ws.co["CO1"])).provenance
    assert extracted["method"] == "llm"

    assert client.patch(base, json={"description": "First edit"}).status_code == 200
    assert client.patch(base, json={"description": "Second edit"}).status_code == 200

    db_session.expire_all()
    prov = db_session.get(CourseOutcome, uuid.UUID(ws.co["CO1"])).provenance
    assert prov["method"] == "manual"
    assert prov["original_value"] == extracted["original_value"]
    assert prov["original_value"]["description"] == "Understand core algorithmic principles and complexity"
    assert prov["edited_by"] == str(default_user.id)
    assert "provenance" not in client.get(f"{API}/course-policies/{ws.policy_id}").text


def test_used_co_po_pso_cannot_be_deleted(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}"

    refused = client.delete(f"{base}/course-outcomes/{ws.co['CO1']}")
    assert refused.status_code == 409
    error = refused.json()["error"]
    assert error["message"] == "CO1 is used in PO1, PSO1 and Q1. Move these first."
    assert [m["label"] for m in error["details"]["used_in"]["mapping"]] == ["PO1", "PSO1"]
    assert [q["question_no"] for q in error["details"]["used_in"]["questions"]] == ["Q1"]

    po = client.delete(f"{base}/program-outcomes/{ws.po['PO2']}")
    assert (po.status_code, po.json()["error"]["message"]) == (409, "PO2 is used in CO2. Move these first.")
    pso = client.delete(f"{base}/program-specific-outcomes/{ws.pso['PSO1']}")
    assert (pso.status_code, pso.json()["error"]["message"]) == (409, "PSO1 is used in CO1. Move these first.")
    assert db_session.get(CourseOutcome, uuid.UUID(ws.co["CO1"])) is not None
    assert _entries(db_session, "cp.edit", ws.policy_id) == []

    # Moved away: now it can go
    for target in ({"po_id": ws.po["PO1"]}, {"pso_id": ws.pso["PSO1"]}):
        assert client.put(f"{base}/mapping", json={"co_id": ws.co["CO1"], "strength": None, **target}).status_code == 200
    assert client.put(
        f"{API}/assessments/{ws.aid}/questions/{ws.q['Q1']}/co-tags", json={"co_ids": [ws.co["CO2"]]}
    ).status_code == 200
    assert client.delete(f"{base}/course-outcomes/{ws.co['CO1']}").status_code == 204


def test_used_co_in_several_assessments_names_each_assessment(client: TestClient, db_session: Session, ws):
    other = db_session.query(Assessment).filter(
        Assessment.class_id == ws.cls.id, Assessment.id != ws.assessment.id
    ).order_by(Assessment.name).first()
    set_review(db_session, class_id=ws.cls.id, cp=True)  # T2.4 gate
    assert _upload_qp(client, other.id, ws.policy_id)["status"] == "succeeded"
    set_review(db_session, class_id=ws.cls.id, cp=False)
    message = client.delete(f"{API}/course-policies/{ws.policy_id}/course-outcomes/{ws.co['CO2']}").json()["error"]["message"]
    first, second = sorted([ws.assessment.name, other.name])
    assert message == f"CO2 is used in PO2 and {first} Q2, {second} Q2. Move these first."


def test_mapping_cell_set_update_and_clear(client: TestClient, db_session: Session, ws):
    url = f"{API}/course-policies/{ws.policy_id}/mapping"

    created = client.put(url, json={"co_id": ws.co["CO2"], "po_id": ws.po["PO1"], "strength": 1})
    assert created.status_code == 200, created.text
    assert created.json()["strength"] == 1
    new_cell = db_session.get(COPOMapping, uuid.UUID(created.json()["id"]))
    assert (new_cell.provenance["method"], new_cell.provenance["original_value"]) == ("manual", None)

    updated = client.put(url, json={"co_id": ws.co["CO1"], "po_id": ws.po["PO1"], "strength": 2})
    assert updated.json()["strength"] == 2
    db_session.expire_all()
    cell = db_session.get(COPOMapping, uuid.UUID(updated.json()["id"]))
    assert cell.provenance["method"] == "manual"
    assert cell.provenance["original_value"] == 3  # as first extracted

    cleared = client.put(url, json={"co_id": ws.co["CO2"], "po_id": ws.po["PO2"], "strength": None})
    assert cleared.status_code == 200
    assert (cleared.json()["strength"], cleared.json()["id"]) == (None, None)
    mappings = client.get(f"{API}/course-policies/{ws.policy_id}").json()["co_po_mappings"]
    assert len(mappings) == 3

    assert client.put(url, json={"co_id": ws.co["CO1"], "po_id": ws.po["PO1"], "strength": 4}).status_code == 422
    assert client.put(url, json={"co_id": ws.co["CO1"], "po_id": ws.po["PO1"], "pso_id": ws.pso["PSO1"], "strength": 1}).status_code == 422
    assert client.put(url, json={"co_id": ws.co["CO1"], "po_id": ws.co["CO2"], "strength": 1}).status_code == 422

    summaries = [e.summary for e in _entries(db_session, "cp.edit", ws.policy_id)]
    assert summaries == ["Set CO2 → PO1 to 1", "Set CO1 → PO1 to 2", "Cleared CO2 → PO2"]


def test_assessment_scheme_items(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}/assessment-scheme"
    scheme_before = client.get(f"{API}/course-policies/{ws.policy_id}").json()["assessment_scheme"]
    cards_before = db_session.query(Assessment).filter(Assessment.class_id == ws.cls.id).count()

    added = client.post(base, json={"assessment_type": "Quiz", "weightage": "5 Marks"})
    assert added.status_code == 201, added.text
    assert added.json()[-1] == {"assessment_type": "Quiz", "weightage": "5 Marks", "rules": ""}
    index = len(added.json()) - 1

    edited = client.patch(f"{base}/{index}", json={"rules": "Two quizzes"})
    assert edited.json()[index]["rules"] == "Two quizzes"
    assert client.patch(f"{base}/99", json={"rules": "x"}).status_code == 404

    remaining = client.delete(f"{base}/{index}")
    assert remaining.status_code == 200
    assert remaining.json() == scheme_before
    assert client.get(f"{API}/course-policies/{ws.policy_id}").json()["assessment_scheme"] == scheme_before
    # The assessment cards are left as they are
    assert db_session.query(Assessment).filter(Assessment.class_id == ws.cls.id).count() == cards_before
    assert len(_entries(db_session, "cp.edit", ws.policy_id)) == 3


# ══════════════════════════════════════════════════════════════════════════════
# 2. Course policy validation, approve, back to DRAFT
# ══════════════════════════════════════════════════════════════════════════════

def test_course_policy_validate(client: TestClient, db_session: Session, ws):
    # Under T4.4, CP extraction syncs the course code. Differing course code triggers COURSE_CODE_MISMATCH:
    ws.cls.course.code = "DIFF-101"
    db_session.commit()
    report = client.get(f"{API}/course-policies/{ws.policy_id}/validate")
    assert report.status_code == 200, report.text
    assert report.json()["errors"] == []
    warnings = _codes(report.json()["warnings"])
    assert "NONSTANDARD_PO_LIST" in warnings
    assert "COURSE_CODE_MISMATCH" in warnings

    base = f"{API}/course-policies/{ws.policy_id}"
    client.post(f"{base}/course-outcomes", json={"code": "CO3", "description": "  "})
    data = client.get(f"{base}/validate").json()
    assert _codes(data["errors"]) == ["CO_DESCRIPTION_MISSING"]
    assert data["errors"][0]["ref"]["label"] == "CO3"
    assert data["errors"][0]["ref"]["kind"] == "course_outcome"
    assert "CO_WITHOUT_PO" in _codes(data["warnings"])


def test_course_policy_validate_without_cos_and_psos(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}"
    db_session.query(COPOMapping).filter(COPOMapping.course_policy_id == uuid.UUID(ws.policy_id)).delete()
    for question_id in ws.q.values():
        client.put(f"{API}/assessments/{ws.aid}/questions/{question_id}/co-tags", json={"co_ids": []})
    for co_id in ws.co.values():
        assert client.delete(f"{base}/course-outcomes/{co_id}").status_code == 204
    assert client.delete(f"{base}/program-specific-outcomes/{ws.pso['PSO1']}").status_code == 204

    data = client.get(f"{base}/validate").json()
    assert _codes(data["errors"]) == ["NO_COURSE_OUTCOMES"]
    assert "NO_PSOS" in _codes(data["warnings"])


def test_approve_course_policy_is_blocked_by_errors_not_warnings(client: TestClient, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}"
    client.patch(f"{base}/course-outcomes/{ws.co['CO2']}", json={"description": ""})

    refused = client.post(f"{base}/approve")
    assert refused.status_code == 409
    error = refused.json()["error"]
    assert error["message"].startswith("Fix 1 problem before verifying the course policy: CO2 has no description")
    assert _codes(error["details"]["errors"]) == ["CO_DESCRIPTION_MISSING"]
    assert client.get(base).json()["review_status"] == "DRAFT"
    assert _entries(db_session, "cp.verify", ws.policy_id) == []

    client.patch(f"{base}/course-outcomes/{ws.co['CO2']}", json={"description": "Design things"})
    # Warnings remain (PO list, course code) and do not block
    assert client.get(f"{base}/validate").json()["warnings"]
    assert client.post(f"{base}/approve").status_code == 200


LOCKED = "This course policy is verified and locked. Only an admin can unlock it."


def test_a_verified_course_policy_is_locked(client: TestClient, db_session: Session, ws):
    """T2.2b: every edit, re-verify, reopen and replace answers 409."""
    base = f"{API}/course-policies/{ws.policy_id}"
    assert client.post(f"{base}/approve").json()["review_status"] == "APPROVED"
    edits_before = len(_entries(db_session, "cp.edit", ws.policy_id))

    requests = {
        "details": lambda: client.patch(base, json={"regulation": "R-2025"}),
        "add CO": lambda: client.post(f"{base}/course-outcomes", json={"code": "CO3", "description": "x"}),
        "edit CO": lambda: client.patch(f"{base}/course-outcomes/{ws.co['CO1']}", json={"description": "y"}),
        "delete CO": lambda: client.delete(f"{base}/course-outcomes/{ws.co['CO2']}"),
        "add PO": lambda: client.post(f"{base}/program-outcomes", json={"code": "PO7", "description": "x"}),
        "edit PO": lambda: client.patch(f"{base}/program-outcomes/{ws.po['PO1']}", json={"description": "y"}),
        "delete PO": lambda: client.delete(f"{base}/program-outcomes/{ws.po['PO1']}"),
        "add PSO": lambda: client.post(f"{base}/program-specific-outcomes", json={"code": "PSO2", "description": "x"}),
        "edit PSO": lambda: client.patch(f"{base}/program-specific-outcomes/{ws.pso['PSO1']}", json={"description": "y"}),
        "delete PSO": lambda: client.delete(f"{base}/program-specific-outcomes/{ws.pso['PSO1']}"),
        "mapping": lambda: client.put(
            f"{base}/mapping", json={"co_id": ws.co["CO2"], "po_id": ws.po["PO1"], "strength": 2}
        ),
        "add scheme": lambda: client.post(f"{base}/assessment-scheme", json={"assessment_type": "Quiz"}),
        "edit scheme": lambda: client.patch(f"{base}/assessment-scheme/0", json={"rules": "x"}),
        "delete scheme": lambda: client.delete(f"{base}/assessment-scheme/0"),
        "re-verify": lambda: client.post(f"{base}/approve"),
        "reopen": lambda: client.post(f"{base}/reopen"),
        "replace": lambda: client.post(
            f"{API}/classes/{ws.cls.id}/course-policy",
            files={"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")},
        ),
    }
    for name, request in requests.items():
        response = request()
        assert response.status_code == 409, f"{name}: {response.status_code} {response.text}"
        assert response.json()["error"]["message"] == LOCKED, name

    data = client.get(base).json()
    assert data["review_status"] == "APPROVED"
    assert data["regulation"] != "R-2025"
    assert len(data["course_outcomes"]) == 2
    assert len(data["assessment_scheme"]) > 0
    assert len(_entries(db_session, "cp.edit", ws.policy_id)) == edits_before
    # Reading and checking still work
    assert client.get(f"{base}/validate").status_code == 200


def test_replace_is_refused_when_the_policy_was_verified_after_queueing(
    client: TestClient, db_session: Session, ws
):
    """The job checks the lock again when it saves."""
    files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
    with patch("modules.cp.cp_service.extract_cp", return_value=EXTRACTED_PLAIN):
        queued = client.post(f"{API}/classes/{ws.cls.id}/course-policy", files=files)
        assert queued.status_code == 202, queued.text
        assert client.post(f"{API}/course-policies/{ws.policy_id}/approve").status_code == 200
        job = finish_job(client, queued)
    assert job["status"] == "failed"
    assert job["error"] == LOCKED
    assert client.get(f"{API}/course-policies/{ws.policy_id}").json()["review_status"] == "APPROVED"


def test_only_an_admin_can_unlock(client: TestClient, client_for, db_session: Session, ws):
    base = f"{API}/course-policies/{ws.policy_id}"
    assert client.post(f"{base}/approve").status_code == 200

    # The owner and other faculty: 404, as if it did not exist
    assert client.post(f"{base}/unlock").status_code == 404
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.post(f"{base}/unlock").status_code == 404
    assert client.get(base).json()["review_status"] == "APPROVED"
    assert _entries(db_session, "cp.unlock", ws.policy_id) == []

    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)
    unlocked = admin.post(f"{base}/unlock")
    assert unlocked.status_code == 200, unlocked.text
    data = unlocked.json()
    assert (data["review_status"], data["reviewed_by"], data["reviewed_at"]) == ("DRAFT", None, None)
    entries = _entries(db_session, "cp.unlock", ws.policy_id)
    assert len(entries) == 1
    assert entries[0].actor_id == admin_user.id
    assert entries[0].class_id == ws.cls.id

    # Unlocking a draft changes nothing and logs nothing
    assert admin.post(f"{base}/unlock").json()["review_status"] == "DRAFT"
    assert len(_entries(db_session, "cp.unlock", ws.policy_id)) == 1

    # Unlocked: the owner can edit and verify again
    assert client.patch(base, json={"regulation": "R-2025"}).status_code == 200
    assert client.post(f"{base}/approve").status_code == 200


def test_course_policy_details_rename_the_course(client: TestClient, db_session: Session, ws):
    """T2.2c: course name and code edits rename the Course (abbreviation removed in T2.2c)
    in the same transaction, audited as course.update."""
    course = ws.cls.course
    response = client.patch(
        f"{API}/course-policies/{ws.policy_id}",
        json={"course_name": "Discrete Structures", "course_code": "CS-777"},
    )
    assert response.status_code == 200, response.text
    db_session.expire_all()
    assert (course.name, course.code) == ("Discrete Structures", "CS-777")
    by_slug = client.get(f"{API}/courses/by-slug/{course.slug}")
    assert by_slug.status_code == 200, by_slug.text
    assert by_slug.json()["id"] == str(course.id)

    entry = _entries(db_session, "course.update", course.id)[-1]
    assert entry.after["code"] == "CS-777"
    assert entry.after["name"] == "Discrete Structures"
    assert entry.class_id == ws.cls.id
    assert len(_entries(db_session, "cp.edit", ws.policy_id)) == 1

    # Other details leave the course alone (1 from CP extraction sync + 1 from rename = 2)
    cleared = client.patch(f"{API}/course-policies/{ws.policy_id}", json={"credits": 3})
    assert cleared.status_code == 200
    db_session.expire_all()
    assert len(_entries(db_session, "course.update", course.id)) == 2


def test_course_code_already_used_by_the_owner_is_refused(client: TestClient, db_session: Session, ws):
    other = client.post(f"{API}/courses", json={"code": "TAKEN-1", "name": "Other course", "abbreviation": "OC"})
    assert other.status_code in (200, 201), other.text

    response = client.patch(
        f"{API}/course-policies/{ws.policy_id}", json={"course_code": "TAKEN-1", "course_name": "Renamed"}
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["message"] == "You already have a course with code 'TAKEN-1'."
    assert error["details"] == {"field": "course_code"}
    # Nothing was saved: not the policy, not the course
    db_session.expire_all()
    assert ws.cls.course.name != "Renamed"
    data = client.get(f"{API}/course-policies/{ws.policy_id}").json()
    assert data["course_code"] != "TAKEN-1"
    assert data["course_name"] != "Renamed"


# ══════════════════════════════════════════════════════════════════════════════
# 3. Question edits
# ══════════════════════════════════════════════════════════════════════════════

def test_question_create_update_delete(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}/questions"

    created = client.post(f"{base}/manual", json={"question_no": "Q3", "max_marks": 4, "question_text": "Prove it"})
    assert created.status_code == 201, created.text
    q3 = created.json()
    assert (q3["display_order"], q3["co_codes"], q3["group_id"]) == (2, [], None)
    row = db_session.get(Question, uuid.UUID(q3["id"]))
    assert (row.provenance["method"], row.provenance["original_value"]) == ("manual", None)

    # "3" is the same question number as "Q3" (marks columns match them alike)
    assert client.post(f"{base}/manual", json={"question_no": "3", "max_marks": 1}).status_code == 409
    assert client.post(f"{base}/manual", json={"question_no": "Q4", "max_marks": 0}).status_code == 422
    assert client.patch(f"{base}/{q3['id']}", json={"question_no": "Q1"}).status_code == 409
    assert client.patch(f"{base}/{q3['id']}", json={"max_marks": None}).status_code == 422
    assert client.patch(f"{base}/{q3['id']}", json={"parent_question_id": q3["id"]}).status_code == 422

    edited = client.patch(f"{base}/{q3['id']}", json={"max_marks": 6, "section": "Section B"})
    assert edited.status_code == 200, edited.text
    assert (edited.json()["max_marks"], edited.json()["section"]) == (6, "Section B")

    assert client.delete(f"{base}/{q3['id']}").status_code == 204
    assert client.delete(f"{base}/{q3['id']}").status_code == 404
    assert [q["question_no"] for q in client.get(base).json()] == ["Q1", "Q2"]

    summaries = [e.summary for e in _entries(db_session, "qp.edit", ws.aid)]
    assert summaries == ["Added question Q3", "Edited question Q3 (max_marks, section)", "Deleted question Q3"]


def test_edited_question_is_manual_and_keeps_the_extracted_value(client: TestClient, db_session: Session, ws):
    url = f"{API}/assessments/{ws.aid}/questions/{ws.q['Q1']}"
    assert client.patch(url, json={"question_text": "Explain Prim's algorithm."}).status_code == 200
    assert client.put(f"{url}/co-tags", json={"co_ids": [ws.co["CO2"]]}).status_code == 200

    db_session.expire_all()
    prov = db_session.get(Question, uuid.UUID(ws.q["Q1"])).provenance
    assert prov["method"] == "manual"
    assert prov["original_value"]["text"] == "Explain Dijkstra's shortest path algorithm."
    assert prov["original_value"]["co_ids"] == ["CO1"]


def test_reorder_questions(client: TestClient, db_session: Session, ws):
    """Old clients' reorder (NEW-19): stored and audited, but the paper is
    still listed in number order."""
    url = f"{API}/assessments/{ws.aid}/questions/reorder"
    reordered = client.put(url, json={"question_ids": [ws.q["Q2"], ws.q["Q1"]]})
    assert reordered.status_code == 200, reordered.text
    assert [q["question_no"] for q in reordered.json()] == ["Q1", "Q2"]
    assert [q["question_no"] for q in client.get(f"{API}/assessments/{ws.aid}/questions").json()] == ["Q1", "Q2"]

    assert client.put(url, json={"question_ids": [ws.q["Q2"]]}).status_code == 422
    assert client.put(url, json={"question_ids": [ws.q["Q2"], ws.q["Q2"]]}).status_code == 422
    entries = _entries(db_session, "qp.edit", ws.aid)
    assert len(entries) == 1
    assert entries[0].after == {"order": [ws.q["Q2"], ws.q["Q1"]]}


def test_co_tags_only_from_the_class_course_policy(client: TestClient, db_session: Session, ws):
    url = f"{API}/assessments/{ws.aid}/questions/{ws.q['Q1']}/co-tags"
    tagged = client.put(url, json={"co_ids": [ws.co["CO1"], ws.co["CO2"]]})
    assert tagged.status_code == 200, tagged.text
    assert sorted(tagged.json()["co_codes"]) == ["CO1", "CO2"]
    assert sorted(tagged.json()["co_ids"]) == sorted([ws.co["CO1"], ws.co["CO2"]])

    other_class = make_class(db_session, class_name="Other", abbreviation="OTH")
    other_co = _upload_cp(client, other_class.id)["course_policy"]["course_outcomes"][0]["id"]
    assert client.put(url, json={"co_ids": [other_co]}).status_code == 422
    assert client.put(url, json={"co_ids": [str(uuid.uuid4())]}).status_code == 422

    cleared = client.put(url, json={"co_ids": []})
    assert cleared.json()["co_codes"] == []
    summaries = [e.summary for e in _entries(db_session, "qp.edit", ws.aid)]
    assert summaries == ["Set the COs of question Q1 to CO1, CO2", "Set the COs of question Q1 to none"]


# ══════════════════════════════════════════════════════════════════════════════
# 4. Optional groups
# ══════════════════════════════════════════════════════════════════════════════

def test_group_rules_and_total(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    q3 = client.post(f"{base}/questions/manual", json={"question_no": "Q3", "max_marks": 8}).json()["id"]
    client.put(f"{base}/questions/{q3}/co-tags", json={"co_ids": [ws.co["CO1"]]})

    # choose_count must be 1 .. members - 1
    assert client.post(f"{base}/question-groups", json={"label": "B", "choose_count": 2, "question_ids": [ws.q["Q2"], q3]}).status_code == 422
    assert client.post(f"{base}/question-groups", json={"label": "B", "choose_count": 0, "question_ids": [ws.q["Q2"], q3]}).status_code == 422
    assert client.post(f"{base}/question-groups", json={"label": "B", "choose_count": 1, "question_ids": [q3]}).status_code == 422
    assert client.post(f"{base}/question-groups", json={"label": "B", "choose_count": 1, "question_ids": [q3, str(uuid.uuid4())]}).status_code == 422

    created = client.post(f"{base}/question-groups", json={"label": "Q2 or Q3", "choose_count": 1, "question_ids": [ws.q["Q2"], q3]})
    assert created.status_code == 201, created.text
    group = created.json()
    assert (group["choose_count"], group["question_nos"]) == (1, ["Q2", "Q3"])
    assert client.get(f"{base}/questions").json()[1]["group_id"] == group["id"]

    # A question can be in one group only
    assert client.post(f"{base}/question-groups", json={"label": "C", "choose_count": 1, "question_ids": [ws.q["Q1"], q3]}).status_code == 409

    # Total = Q1 (5) + best 1 of Q2 (5) / Q3 (8) = 13; the assessment is out of 10
    report = client.get(f"{base}/questions/validate").json()
    assert report["errors"] == []
    mismatch = [w for w in report["warnings"] if w["code"] == "TOTAL_MARKS_MISMATCH"]
    assert mismatch and "add up to 13 marks" in mismatch[0]["message"]

    assert client.patch(f"{base}/question-groups/{group['id']}", json={"choose_count": 2}).status_code == 422
    widened = client.patch(f"{base}/question-groups/{group['id']}", json={"question_ids": [ws.q["Q1"], ws.q["Q2"], q3], "choose_count": 2})
    assert widened.status_code == 200, widened.text
    # Best 2 of 5 / 5 / 8 = 13 again; now via all three
    assert widened.json()["question_nos"] == ["Q1", "Q2", "Q3"]

    # Deleting members can break the rule: validation reports it
    assert client.delete(f"{base}/questions/{q3}").status_code == 204
    assert _codes(client.get(f"{base}/questions/validate").json()["errors"]) == ["INVALID_GROUP_RULE"]

    assert client.delete(f"{base}/question-groups/{group['id']}").status_code == 204
    assert all(q["group_id"] is None for q in client.get(f"{base}/questions").json())
    assert client.get(f"{base}/question-groups").json() == []

    summaries = [e.summary for e in _entries(db_session, "qp.edit", ws.aid)]
    # The label follows the members (NEW-11): the typed "Q2 or Q3" is ignored
    assert "Added optional group Q2–Q3 (any 1 of 2)" in summaries
    assert "Edited optional group Q2–Q3 (label, choose_count, question_ids)" in summaries
    assert summaries[-1] == "Deleted optional group Q1–Q2"


def test_deleting_the_question_paper_deletes_its_groups(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    client.post(f"{base}/question-groups", json={"label": "A", "choose_count": 1, "question_ids": list(ws.q.values())})
    assert client.delete(f"{base}/questions").status_code == 204
    assert db_session.query(QuestionGroup).filter(QuestionGroup.assessment_id == ws.assessment.id).count() == 0


# ══════════════════════════════════════════════════════════════════════════════
# 5. Question paper validation, approve, back to DRAFT
# ══════════════════════════════════════════════════════════════════════════════

def test_question_paper_validate_and_blocked_approve(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    report = client.get(f"{base}/questions/validate")
    assert report.status_code == 200, report.text
    assert report.json() == {"errors": [], "warnings": []}

    q3 = client.post(f"{base}/questions/manual", json={"question_no": "Q3", "max_marks": 2.25}).json()["id"]
    data = client.get(f"{base}/questions/validate").json()
    assert _codes(data["errors"]) == ["QUESTION_WITHOUT_CO"]
    assert data["errors"][0]["ref"] == {"kind": "question", "id": q3, "label": "Q3"}
    assert set(_codes(data["warnings"])) == {"TOTAL_MARKS_MISMATCH", "MARKS_NOT_HALF_STEPS"}

    refused = client.post(f"{base}/questions/approve")
    assert refused.status_code == 409
    assert _codes(refused.json()["error"]["details"]["errors"]) == ["QUESTION_WITHOUT_CO"]
    assert client.get(base).json()["qp_review_status"] == "DRAFT"

    client.put(f"{base}/questions/{q3}/co-tags", json={"co_ids": [ws.co["CO2"]]})
    # Only warnings left: verify works
    assert client.post(f"{base}/questions/approve").status_code == 200


def test_question_paper_parent_and_sub_parts(client: TestClient, db_session: Session, ws):
    """T2.3b (DEC-67): a question with sub-parts is scored through them."""
    base = f"{API}/assessments/{ws.aid}"
    sub = client.post(
        f"{base}/questions/manual", json={"question_no": "Q1(a)", "max_marks": 5, "parent_question_id": ws.q["Q1"]}
    ).json()["id"]

    # Q1 lost its own CO when it got a sub-part; the sub-part needs one
    questions = {q["question_no"]: q for q in client.get(f"{base}/questions").json()}
    assert questions["Q1"]["co_codes"] == []
    assert _entries(db_session, "qp.edit", ws.aid)[-1].after["parent_co_codes_removed"] == ["CO1"]
    data = client.get(f"{base}/questions/validate").json()
    assert _codes(data["errors"]) == ["QUESTION_WITHOUT_CO"]
    assert data["errors"][0]["ref"]["label"] == "Q1(a)"

    client.put(f"{base}/questions/{sub}/co-tags", json={"co_ids": [ws.co["CO1"]]})
    data = client.get(f"{base}/questions/validate").json()
    # Q1 needs no CO; it counts as its sub-part: 5 + 5 = 10, the assessment's total
    assert data["errors"] == []
    assert "TOTAL_MARKS_MISMATCH" not in _codes(data["warnings"])

    # A parent takes no CO
    refused = client.put(f"{base}/questions/{ws.q['Q1']}/co-tags", json={"co_ids": [ws.co["CO1"]]})
    assert refused.status_code == 422
    assert "scored through its sub-parts" in refused.json()["error"]["message"]


def test_question_paper_dominant_co_and_duplicates(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    client.put(f"{base}/questions/{ws.q['Q2']}/co-tags", json={"co_ids": [ws.co["CO1"]]})
    assert "CO_DOMINATES" in _codes(client.get(f"{base}/questions/validate").json()["warnings"])

    # Rows saved before these checks existed: the validator still finds them
    q2 = db_session.get(Question, uuid.UUID(ws.q["Q2"]))
    q2.question_no, q2.max_marks = "1", Decimal("0")
    db_session.commit()
    errors = _codes(client.get(f"{base}/questions/validate").json()["errors"])
    assert errors.count("DUPLICATE_QUESTION_NO") == 2
    assert "MARKS_NOT_POSITIVE" in errors


QP_LOCKED = "This question paper is verified and locked. Only an admin can unlock it."


def test_a_verified_question_paper_is_locked(client: TestClient, db_session: Session, ws):
    """T2.3: every question / group edit, re-verify, reopen, replace and delete answers 409."""
    base = f"{API}/assessments/{ws.aid}"
    group = client.post(
        f"{base}/question-groups", json={"label": "A", "choose_count": 1, "question_ids": list(ws.q.values())}
    ).json()
    assert client.post(f"{base}/questions/approve").json()["qp_review_status"] == "APPROVED"
    edits_before = len(_entries(db_session, "qp.edit", ws.aid))

    requests = {
        "add question": lambda: client.post(f"{base}/questions/manual", json={"question_no": "Q3", "max_marks": 2}),
        "edit question": lambda: client.patch(f"{base}/questions/{ws.q['Q1']}", json={"question_text": "Changed"}),
        "delete question": lambda: client.delete(f"{base}/questions/{ws.q['Q2']}"),
        "reorder": lambda: client.put(f"{base}/questions/reorder", json={"question_ids": [ws.q["Q2"], ws.q["Q1"]]}),
        "co tags": lambda: client.put(f"{base}/questions/{ws.q['Q2']}/co-tags", json={"co_ids": [ws.co["CO1"]]}),
        "add group": lambda: client.post(
            f"{base}/question-groups", json={"label": "B", "choose_count": 1, "question_ids": list(ws.q.values())}
        ),
        "edit group": lambda: client.patch(f"{base}/question-groups/{group['id']}", json={"label": "B"}),
        "delete group": lambda: client.delete(f"{base}/question-groups/{group['id']}"),
        "re-verify": lambda: client.post(f"{base}/questions/approve"),
        "reopen": lambda: client.post(f"{base}/questions/reopen"),
        "delete paper": lambda: client.delete(f"{base}/questions"),
        "replace": lambda: client.post(
            f"{base}/questions", params={"course_policy_id": ws.policy_id, "replace": "true"},
            files={"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")},
        ),
    }
    for name, request in requests.items():
        response = request()
        assert response.status_code == 409, f"{name}: {response.status_code} {response.text}"
        assert response.json()["error"]["message"] == QP_LOCKED, name

    assert client.get(base).json()["qp_review_status"] == "APPROVED"
    questions = client.get(f"{base}/questions").json()
    assert [q["question_no"] for q in questions] == ["Q1", "Q2"]
    assert questions[0]["question_text"] != "Changed"
    assert client.get(f"{base}/question-groups").json()[0]["label"] == "Q1–Q2"
    assert len(_entries(db_session, "qp.edit", ws.aid)) == edits_before
    # Reading and checking still work
    assert client.get(f"{base}/questions/validate").status_code == 200


def test_qp_replace_is_refused_when_verified_after_queueing(client: TestClient, db_session: Session, ws):
    """The job checks the lock again when it saves."""
    set_review(db_session, class_id=ws.cls.id, cp=True)  # T2.4 gate
    with patch("modules.qp.qp_service.extract_pdf_text", return_value={"raw_text": "Synthetic QP"}):
        queued = client.post(
            f"{API}/assessments/{ws.aid}/questions", params={"course_policy_id": ws.policy_id, "replace": "true"},
            files={"file": ("qp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")},
        )
        assert queued.status_code == 202, queued.text
        assert client.post(f"{API}/assessments/{ws.aid}/questions/approve").status_code == 200
        job = finish_job(client, queued)
    assert job["status"] == "failed"
    assert job["error"] == QP_LOCKED
    assert client.get(f"{API}/assessments/{ws.aid}").json()["qp_review_status"] == "APPROVED"
    assert sorted(q["id"] for q in client.get(f"{API}/assessments/{ws.aid}/questions").json()) == sorted(ws.q.values())


def test_only_an_admin_can_unlock_a_question_paper(client: TestClient, client_for, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}"
    assert client.post(f"{base}/questions/approve").status_code == 200

    # The owner and other faculty: 404, as if it did not exist
    assert client.post(f"{base}/questions/unlock").status_code == 404
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    assert other.post(f"{base}/questions/unlock").status_code == 404
    assert client.get(base).json()["qp_review_status"] == "APPROVED"
    assert _entries(db_session, "qp.unlock", ws.aid) == []

    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)
    unlocked = admin.post(f"{base}/questions/unlock")
    assert unlocked.status_code == 200, unlocked.text
    data = unlocked.json()
    assert (data["qp_review_status"], data["qp_reviewed_by"], data["qp_reviewed_at"]) == ("DRAFT", None, None)
    entries = _entries(db_session, "qp.unlock", ws.aid)
    assert len(entries) == 1
    assert entries[0].actor_id == admin_user.id
    assert entries[0].class_id == ws.cls.id

    # Unlocking a draft changes nothing and logs nothing
    assert admin.post(f"{base}/questions/unlock").json()["qp_review_status"] == "DRAFT"
    assert len(_entries(db_session, "qp.unlock", ws.aid)) == 1

    # Unlocked: the owner can edit and verify again
    assert client.patch(f"{base}/questions/{ws.q['Q1']}", json={"question_text": "Changed"}).status_code == 200
    assert client.post(f"{base}/questions/approve").status_code == 200


# ══════════════════════════════════════════════════════════════════════════════
# 6. Access
# ══════════════════════════════════════════════════════════════════════════════

def _write_requests(ws) -> list[tuple[str, str, dict | None]]:
    cp = f"{API}/course-policies/{ws.policy_id}"
    qp = f"{API}/assessments/{ws.aid}"
    return [
        ("patch", cp, {"regulation": "R"}),
        ("post", f"{cp}/course-outcomes", {"code": "CO9", "description": "x"}),
        ("patch", f"{cp}/course-outcomes/{ws.co['CO2']}", {"description": "x"}),
        ("delete", f"{cp}/course-outcomes/{ws.co['CO2']}", None),
        ("post", f"{cp}/program-outcomes", {"code": "PO9", "description": "x"}),
        ("patch", f"{cp}/program-outcomes/{ws.po['PO1']}", {"description": "x"}),
        ("delete", f"{cp}/program-outcomes/{ws.po['PO1']}", None),
        ("post", f"{cp}/program-specific-outcomes", {"code": "PSO9", "description": "x"}),
        ("patch", f"{cp}/program-specific-outcomes/{ws.pso['PSO1']}", {"description": "x"}),
        ("delete", f"{cp}/program-specific-outcomes/{ws.pso['PSO1']}", None),
        ("put", f"{cp}/mapping", {"co_id": ws.co["CO2"], "po_id": ws.po["PO1"], "strength": 1}),
        ("post", f"{cp}/assessment-scheme", {"assessment_type": "Quiz"}),
        ("patch", f"{cp}/assessment-scheme/0", {"rules": "x"}),
        ("delete", f"{cp}/assessment-scheme/0", None),
        ("get", f"{cp}/validate", None),
        ("post", f"{qp}/questions/manual", {"question_no": "Q9", "max_marks": 1}),
        ("patch", f"{qp}/questions/{ws.q['Q1']}", {"question_text": "x"}),
        ("delete", f"{qp}/questions/{ws.q['Q1']}", None),
        ("put", f"{qp}/questions/reorder", {"question_ids": [ws.q["Q2"], ws.q["Q1"]]}),
        ("put", f"{qp}/questions/{ws.q['Q1']}/co-tags", {"co_ids": [ws.co["CO2"]]}),
        ("get", f"{qp}/questions/validate", None),
        ("get", f"{qp}/question-groups", None),
        ("post", f"{qp}/question-groups", {"label": "A", "choose_count": 1, "question_ids": list(ws.q.values())}),
    ]


def test_other_faculty_get_404_on_every_endpoint(client: TestClient, client_for, db_session: Session, ws):
    other = client_for(make_user(db_session, full_name="Other Teacher"))
    group = client.post(
        f"{API}/assessments/{ws.aid}/question-groups",
        json={"label": "A", "choose_count": 1, "question_ids": list(ws.q.values())},
    ).json()
    requests = _write_requests(ws)[:-1] + [
        ("patch", f"{API}/assessments/{ws.aid}/question-groups/{group['id']}", {"label": "B"}),
        ("delete", f"{API}/assessments/{ws.aid}/question-groups/{group['id']}", None),
    ]
    entries_before = db_session.query(AuditLog).filter(AuditLog.class_id == ws.cls.id).count()
    for method, url, body in requests:
        response = getattr(other, method)(url, **({"json": body} if body is not None else {}))
        assert response.status_code == 404, f"{method.upper()} {url}: {response.status_code} {response.text}"
    db_session.expire_all()
    assert db_session.query(AuditLog).filter(AuditLog.class_id == ws.cls.id).count() == entries_before
    assert client_for(None).patch(requests[0][1], json={"regulation": "R"}).status_code == 401


def test_admin_may_edit_anyone_s(client_for, db_session: Session, ws):
    admin_user = make_user(db_session, role="ADMIN", full_name="Admin Person")
    admin = client_for(admin_user)
    response = admin.patch(f"{API}/course-policies/{ws.policy_id}", json={"regulation": "R-2026"})
    assert response.status_code == 200, response.text
    created = admin.post(f"{API}/assessments/{ws.aid}/questions/manual", json={"question_no": "Q3", "max_marks": 1})
    assert created.status_code == 201, created.text
    entry = _entries(db_session, "qp.edit", ws.aid)[-1]
    assert entry.actor_id == admin_user.id


def test_audit_entries_hold_ids_and_changed_fields(client: TestClient, db_session: Session, ws, default_user: User):
    client.patch(f"{API}/assessments/{ws.aid}/questions/{ws.q['Q1']}", json={"max_marks": 6})
    entry = _entries(db_session, "qp.edit", ws.aid)[0]
    assert entry.entity_type == "assessment"
    assert entry.actor_id == default_user.id
    assert entry.class_id == ws.cls.id
    assert entry.before == {"question_id": ws.q["Q1"], "question_no": "Q1", "max_marks": 5.0}
    assert entry.after == {"question_id": ws.q["Q1"], "max_marks": 6.0}


def test_structural_question_edits_wait_for_marks_to_go(client: TestClient, db_session: Session, ws):
    # Marks need a verified QP (T2.4); then, as after an admin unlock, the QP is a draft again
    set_review(db_session, assessment_id=ws.aid, qp=True)
    files = template_file(client, ws.aid)
    uploaded = client.post(f"{API}/assessments/{ws.aid}/marks-uploads", files=files)
    assert uploaded.status_code in (200, 201), uploaded.text
    set_review(db_session, assessment_id=ws.aid, qp=False)

    base = f"{API}/assessments/{ws.aid}/questions"
    for response in (
        client.post(f"{base}/manual", json={"question_no": "Q3", "max_marks": 2}),
        client.delete(f"{base}/{ws.q['Q1']}"),
        client.patch(f"{base}/{ws.q['Q1']}", json={"max_marks": 9}),
    ):
        assert response.status_code == 409, response.text
        assert "Marks are uploaded for this assessment" in response.json()["error"]["message"]
    # Wording and CO tags can still be fixed
    assert client.patch(f"{base}/{ws.q['Q1']}", json={"question_text": "Reworded"}).status_code == 200
    assert client.put(f"{base}/{ws.q['Q1']}/co-tags", json={"co_ids": [ws.co["CO2"]]}).status_code == 200
    # The log holds no student data
    logged = " ".join(str((e.before, e.after, e.summary)) for e in _entries(db_session, "qp.edit", ws.aid))
    assert "Alice" not in logged and "STU-001" not in logged


def test_deleting_a_parent_makes_its_sub_parts_top_level(client: TestClient, db_session: Session, ws):
    base = f"{API}/assessments/{ws.aid}/questions"
    sub = client.post(
        f"{base}/manual", json={"question_no": "Q2(a)", "max_marks": 5, "parent_question_id": ws.q["Q2"]}
    ).json()["id"]
    assert client.delete(f"{base}/{ws.q['Q2']}").status_code == 204
    remaining = {q["id"]: q for q in client.get(base).json()}
    assert remaining[sub]["parent_question_id"] is None


def test_course_policy_read_explains_each_scheme_row(client: TestClient, ws):
    """T2.2: the review page shows the type and marks each scheme row makes."""
    data = client.get(f"{API}/course-policies/{ws.policy_id}").json()
    rows = data["assessment_scheme_rows"]
    assert len(rows) == len(data["assessment_scheme"])
    # ICA row makes no card (T4.3)
    scheme = data["assessment_scheme"]
    ica_index = next(i for i, item in enumerate(scheme) if "ICA" in item.get("assessment_type", ""))
    ica_row = rows[ica_index]
    assert ica_row["cards"] == 0 and ica_row["is_total"]
    assert any(row["scaled_marks"] == 50 for row in rows)

    # Follows edits of the scheme
    edited = client.patch(f"{API}/course-policies/{ws.policy_id}/assessment-scheme/0", json={"assessment_type": "Quiz", "weightage": "5 Marks", "rules": ""})
    assert edited.status_code == 200
    assert client.get(f"{API}/course-policies/{ws.policy_id}").json()["assessment_scheme_rows"][0]["type"] == "Quiz"


def test_academic_year_override_extraction_and_edit(client: TestClient, db_session: Session):
    """T2.2c (DEC-58): CP academic year wins on extraction and review edit."""
    cls = make_class(db_session, class_name="AY Override Class", academic_year="2023-24")

    # 1. Extraction override
    custom_cp = {
        "metadata": {
            "course_name": "Operating Systems",
            "course_code": "CS301",
            "academic_year": "2025-26",
        },
        "course_outcomes": [{"id": "CO1", "description": "OS principles"}],
        "program_outcomes": [{"id": "PO1", "description": "Engg knowledge"}],
        "program_specific_outcomes": [],
        "co_po_mapping": {"CO1": {"PO1": 3}},
        "assessment_scheme": [{"assessment_type": "Mid-Term", "weightage": "20"}],
    }
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "sample", "pages": [], "tables": []}):
        with patch("services.course_policy_service.extract_course_policy", return_value={
            "parsed_data": custom_cp, "validation": {"valid": True}, "methods": {}
        }):
            files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
            resp = client.post(f"{API}/classes/{cls.id}/course-policy", files=files)
            body = finish_cp_upload(client, resp)

    policy = body["course_policy"]
    assert policy["academic_year"] == "2025-26"
    assert policy["academic_year_updated"] == "2025-26"

    db_session.expire_all()
    from models import Class
    cls_db = db_session.get(Class, cls.id)
    assert cls_db.academic_year == "2025-26"

    audit_entry = db_session.scalar(
        select(AuditLog).where(AuditLog.class_id == cls.id, AuditLog.action == "class.update")
    )
    assert audit_entry is not None
    assert audit_entry.before == {"academic_year": "2023-24"}
    assert audit_entry.after == {"academic_year": "2025-26"}

    # 2. Review edit override
    patch_resp = client.patch(
        f"{API}/course-policies/{policy['id']}",
        json={"academic_year": "2026-27"},
    )
    assert patch_resp.status_code == 200, patch_resp.text
    patched_policy = patch_resp.json()
    assert patched_policy["academic_year"] == "2026-27"
    assert patched_policy["academic_year_updated"] == "2026-27"

    db_session.expire_all()
    cls_db = db_session.get(Class, cls.id)
    assert cls_db.academic_year == "2026-27"


def test_no_ica_card_created(client: TestClient, db_session: Session):
    """T4.3: ICA / total rows do not get a card."""
    cls = make_class(db_session, class_name="ICA Class", academic_year="2025-26")
    custom_cp = {
        "metadata": {"course_name": "Digital Logic", "course_code": "CS201", "academic_year": "2025-26"},
        "course_outcomes": [{"id": "CO1", "description": "Boolean algebra"}],
        "program_outcomes": [{"id": "PO1", "description": "Engineering Knowledge"}],
        "program_specific_outcomes": [],
        "co_po_mapping": {"CO1": {"PO1": 3}},
        "assessment_scheme": [
            {"assessment_type": "Class Test", "weightage": "20 Marks", "rules": ""},
            {"assessment_type": "ICA (Internal Continuous Assessment)", "weightage": "50 Marks", "rules": ""},
        ],
    }
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "sample", "pages": [], "tables": []}):
        with patch("services.course_policy_service.extract_course_policy", return_value={
            "parsed_data": custom_cp, "validation": {"valid": True}, "methods": {}
        }):
            files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
            resp = client.post(f"{API}/classes/{cls.id}/course-policy", files=files)
            finish_cp_upload(client, resp)

    assessments = client.get(f"{API}/classes/{cls.id}/assessments").json()
    assert not any(a["type"] == "ICA" or "ICA" in a["name"] for a in assessments)


def test_scheme_edit_syncs_cards_and_skips_cards_with_data(client: TestClient, db_session: Session):
    """T2.2c (DEC-60): Editing scheme updates/creates/deletes matching cards without data; leaves cards with data."""
    cls = make_class(db_session, class_name="Scheme Sync Class", academic_year="2025-26")
    custom_cp = {
        "metadata": {"course_name": "Software Engg", "course_code": "CS401", "academic_year": "2025-26"},
        "course_outcomes": [{"id": "CO1", "description": "Design patterns"}],
        "program_outcomes": [{"id": "PO1", "description": "Software design"}],
        "program_specific_outcomes": [],
        "co_po_mapping": {"CO1": {"PO1": 3}},
        "assessment_scheme": [
            {"assessment_type": "Mini Project", "weightage": "15 Marks", "rules": ""},
            {"assessment_type": "Class Test", "weightage": "20 Marks", "rules": ""},
        ],
    }
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "sample", "pages": [], "tables": []}):
        with patch("services.course_policy_service.extract_course_policy", return_value={
            "parsed_data": custom_cp, "validation": {"valid": True}, "methods": {}
        }):
            files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
            resp = client.post(f"{API}/classes/{cls.id}/course-policy", files=files)
            uploaded = finish_cp_upload(client, resp)

    policy_id = uploaded["course_policy"]["id"]

    # 1. Update row 0 (Mini Project) -> updates matching card
    patch_resp = client.patch(
        f"{API}/course-policies/{policy_id}/assessment-scheme/0",
        json={"assessment_type": "Capstone Project", "weightage": "25 Marks", "type": "Project"},
    )
    assert patch_resp.status_code == 200
    cards = {a["name"]: a for a in client.get(f"{API}/classes/{cls.id}/assessments").json()}
    assert "Mini Project" not in cards
    assert "Capstone Project" in cards
    assert cards["Capstone Project"]["total_marks"] == 25
    assert cards["Capstone Project"]["type"] == "Project"

    # 2. Add row -> creates new assessment card
    add_resp = client.post(
        f"{API}/course-policies/{policy_id}/assessment-scheme",
        json={"assessment_type": "Surprise Quiz", "weightage": "10 Marks", "type": "Quiz"},
    )
    assert add_resp.status_code == 201
    cards = {a["name"]: a for a in client.get(f"{API}/classes/{cls.id}/assessments").json()}
    assert "Surprise Quiz" in cards
    assert cards["Surprise Quiz"]["total_marks"] == 10
    assert cards["Surprise Quiz"]["type"] == "Quiz"

    # 3. Delete row 2 (Surprise Quiz) -> deletes matching card
    del_resp = client.delete(f"{API}/course-policies/{policy_id}/assessment-scheme/2")
    assert del_resp.status_code == 200
    cards = {a["name"]: a for a in client.get(f"{API}/classes/{cls.id}/assessments").json()}
    assert "Surprise Quiz" not in cards

    # 4. Add data to Class Test (upload a question)
    class_test_card = cards["Class Test"]
    q_resp = client.post(
        f"{API}/assessments/{class_test_card['id']}/questions/manual",
        json={"question_no": "Q1", "max_marks": 5},
    )
    assert q_resp.status_code == 201

    # Now attempt to edit Class Test scheme row (index 1) -> card has data, not changed, warning set
    edit_with_data = client.patch(
        f"{API}/course-policies/{policy_id}/assessment-scheme/1",
        json={"assessment_type": "Mid-Term Exam", "weightage": "30 Marks"},
    )
    assert edit_with_data.status_code == 200
    policy_data = client.get(f"{API}/course-policies/{policy_id}").json()
    assert policy_data["assessment_warning"] is not None
    assert "Class Test" in policy_data["assessment_warning"]
    cards_after = {a["name"]: a for a in client.get(f"{API}/classes/{cls.id}/assessments").json()}
    # Card was not changed
    assert "Class Test" in cards_after

    # Attempt to delete Class Test scheme row (index 1) -> card has data, not deleted, warning set
    del_with_data = client.delete(f"{API}/course-policies/{policy_id}/assessment-scheme/1")
    assert del_with_data.status_code == 200
    policy_data = client.get(f"{API}/course-policies/{policy_id}").json()
    assert policy_data["assessment_warning"] is not None
    assert "Class Test" in policy_data["assessment_warning"]
    cards_after_del = {a["name"]: a for a in client.get(f"{API}/classes/{cls.id}/assessments").json()}
    assert "Class Test" in cards_after_del


def test_scheme_type_edit(client: TestClient, db_session: Session):
    """T2.2c: Assessment type in scheme is editable (dropdown of assessment types) and syncs."""
    cls = make_class(db_session, class_name="Type Edit Class", academic_year="2025-26")
    custom_cp = {
        "metadata": {"course_name": "Networks", "course_code": "CS302", "academic_year": "2025-26"},
        "course_outcomes": [{"id": "CO1", "description": "TCP/IP"}],
        "program_outcomes": [{"id": "PO1", "description": "Networking"}],
        "program_specific_outcomes": [],
        "co_po_mapping": {"CO1": {"PO1": 3}},
        "assessment_scheme": [
            {"assessment_type": "Seminar", "weightage": "10 Marks", "rules": ""},
        ],
    }
    with patch("modules.cp.cp_service.extract_cp", return_value={"raw_text": "sample", "pages": [], "tables": []}):
        with patch("services.course_policy_service.extract_course_policy", return_value={
            "parsed_data": custom_cp, "validation": {"valid": True}, "methods": {}
        }):
            files = {"file": ("cp.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")}
            resp = client.post(f"{API}/classes/{cls.id}/course-policy", files=files)
            uploaded = finish_cp_upload(client, resp)

    policy_id = uploaded["course_policy"]["id"]
    # Change type to "Presentation"
    patch_resp = client.patch(
        f"{API}/course-policies/{policy_id}/assessment-scheme/0",
        json={"type": "Presentation"},
    )
    assert patch_resp.status_code == 200
    scheme = client.get(f"{API}/course-policies/{policy_id}").json()
    assert scheme["assessment_scheme"][0]["type"] == "Presentation"
    assert scheme["assessment_scheme_rows"][0]["type"] == "Presentation"

    # Card type is also updated
    cards = client.get(f"{API}/classes/{cls.id}/assessments").json()
    assert cards[0]["type"] == "Presentation"

