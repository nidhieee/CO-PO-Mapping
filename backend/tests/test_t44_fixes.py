"""Tests for Task T4.4 (UI/UX fixes from full-flow test):
1. Course name and code overwritten from CP on persist and verify.
2. Duplicate CP course code retains existing code, overwrites name, and sets duplicate_code_warning.
3. Class strength and course student counts sync from marks on upload, replace, add/remove student.
4. Quiz unprinted CO tags stripping: questions start untagged unless explicitly printed in paper text.
5. Display name (show on cards) removed from API schemas.
"""

import io
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Assessment, Class, Course, CourseOutcome, CoursePolicy, Document, Question, Student, StudentMark, User
from schemas.class_ import ClassCreate, ClassRead, ClassUpdate
from schemas.course import CourseCreate, CourseRead, CourseUpdate
from services import class_service, course_policy_service, question_service, stats_service
from services.marks_edit_service import add_student, remove_student
from services.marks_template_service import _commit, _Paper
from services.question_service import _strip_quiz_unprinted_cos, _save_extracted_questions
from tests.conftest import auth_headers, make_assessment, make_class, make_course, make_user


API = "/api/v1"


def _fake_extraction(course_name="Software Architecture", course_code="SE-501", academic_year="2025-26"):
    return {
        "parsed_data": {
            "metadata": {
                "course_name": course_name,
                "course_code": course_code,
                "academic_year": academic_year,
                "course_abbreviation": "SA",
                "department": "Computer Science",
            },
            "course_outcomes": [
                {"id": "CO1", "description": "Design modular systems"},
                {"id": "CO2", "description": "Evaluate architectural patterns"},
            ],
            "program_outcomes": [
                {"id": "PO1", "description": "Engineering Knowledge"},
            ],
            "program_specific_outcomes": [],
            "co_po_mapping": {
                "CO1": {"PO1": 3},
                "CO2": {"PO1": 2},
            },
            "assessment_scheme": [
                {"assessment_type": "Mid-Term", "weightage": "20", "rules": "Best of 1"},
            ],
        },
        "validation": {"valid": True},
        "methods": {},
    }


def test_cp_overwrites_course_name_and_code_on_persist_and_approve(client: TestClient, db_session: Session):
    user = make_user(db_session, role="FACULTY")
    course = make_course(db_session, owner_id=user.id, code="CS100", name="Initial Name", abbreviation="CS")
    klass = make_class(db_session, course=course, academic_year="2025-26")

    extraction = _fake_extraction(course_name="New Operating Systems", course_code="CS-201")
    policy, _ = course_policy_service.persist_course_policy(
        db_session,
        user,
        class_id=klass.id,
        content=b"%PDF-1.4 fake CP",
        filename="policy.pdf",
        extraction=extraction,
    )
    db_session.commit()

    db_session.refresh(course)
    assert course.name == "New Operating Systems"
    assert course.code == "CS-201"
    assert course.slug == "cs"

    # Now verify approve also updates if policy details were edited
    policy.course_name = "Final Verified Name"
    policy.course_code = "CS-202"
    db_session.commit()

    course_policy_service.approve_course_policy(db_session, user, policy.id)
    db_session.commit()

    db_session.refresh(course)
    assert course.name == "Final Verified Name"
    assert course.code == "CS-202"


def test_cp_duplicate_code_keeps_old_code_overwrites_name_and_sets_warning(client: TestClient, db_session: Session):
    user = make_user(db_session, role="FACULTY")
    # Course 1 has code 'CS-TAKEN'
    course1 = make_course(db_session, owner_id=user.id, code="CS-TAKEN", name="Course One", abbreviation="C1")
    # Course 2 has code 'CS-OLD'
    course2 = make_course(db_session, owner_id=user.id, code="CS-OLD", name="Course Two", abbreviation="C2")
    klass2 = make_class(db_session, course=course2, academic_year="2025-26")

    # Upload CP to course 2 attempting to claim 'CS-TAKEN'
    extraction = _fake_extraction(course_name="Overwritten Name Two", course_code="CS-TAKEN")
    policy, _ = course_policy_service.persist_course_policy(
        db_session,
        user,
        class_id=klass2.id,
        content=b"%PDF-1.4 fake CP",
        filename="policy.pdf",
        extraction=extraction,
    )
    db_session.commit()

    db_session.refresh(course2)
    # Old code is preserved, name is overwritten
    assert course2.code == "CS-OLD"
    assert course2.name == "Overwritten Name Two"

    # duplicate_code_warning is set on the policy
    assert policy.duplicate_code_warning is not None
    assert "CS-TAKEN" in policy.duplicate_code_warning
    assert "CS-OLD" in policy.duplicate_code_warning

    # API GET returns duplicate_code_warning
    res = client.get(f"{API}/course-policies/{policy.id}", headers=auth_headers(user))
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["duplicate_code_warning"] == policy.duplicate_code_warning

    # Verify approve also respects duplicate code warning
    policy.course_code = "CS-TAKEN"
    db_session.commit()
    course_policy_service.approve_course_policy(db_session, user, policy.id)
    db_session.commit()
    db_session.refresh(course2)
    assert course2.code == "CS-OLD"
    assert policy.duplicate_code_warning is not None


def test_student_count_sync_from_marks(client: TestClient, db_session: Session):
    user = make_user(db_session, role="FACULTY")
    course = make_course(db_session, owner_id=user.id)
    klass = make_class(db_session, course=course)

    assessment = make_assessment(
        db_session,
        class_id=klass.id,
        name="Quiz 1",
        type="Quiz",
        total_marks=10,
    )
    q1 = Question(
        assessment_id=assessment.id,
        class_id=klass.id,
        question_no="Q1",
        max_marks=Decimal("10"),
        display_order=0,
    )
    db_session.add(q1)
    db_session.flush()

    # Initial strength is None or 0
    assert (klass.strength or 0) == 0

    # Simulate committing marks for 3 students
    checked = {
        "students": [
            {"sap_id": "60001", "roll_no": "1", "name": "Alice", "cells": [(Decimal("8"), False)]},
            {"sap_id": "60002", "roll_no": "2", "name": "Bob", "cells": [(Decimal("9"), False)]},
            {"sap_id": "60003", "roll_no": "3", "name": "Charlie", "cells": [(Decimal("7"), False)]},
        ],
        "warnings": [],
        "ignored_rows": 0,
    }
    from modules.marks import marks_template as tpl
    spec = tpl.TemplateSpec(
        assessment_id=str(assessment.id),
        exam="Quiz 1",
        course="Course",
        class_text="Class",
        total_marks=Decimal("10"),
        columns=[tpl.TemplateColumn(id=str(q1.id), label="Q1", max_marks=Decimal("10"))],
        compulsory=[0],
    )
    paper = _Paper(spec=spec, questions=[q1])
    upload, _ = _commit(
        db_session,
        user,
        assessment,
        paper,
        checked,
        {},
        content=b"test-marks",
        filename="marks.xlsx",
        replacing=False,
    )
    db_session.commit()

    db_session.refresh(klass)
    assert klass.strength == 3
    counts = stats_service.course_counts(db_session, [course.id])
    assert counts[course.id]["student_count"] == 3

    # Add a student via marks_edit_service
    student4 = add_student(db_session, user, assessment.id, {"sap_id": "60004", "name": "Diana"})
    db_session.commit()
    db_session.refresh(klass)
    assert klass.strength == 4
    counts = stats_service.course_counts(db_session, [course.id])
    assert counts[course.id]["student_count"] == 4

    # Remove the student
    remove_student(db_session, user, assessment.id, student4.id)
    db_session.commit()
    db_session.refresh(klass)
    assert klass.strength == 3

    # Wipe questions/marks via question paper replacement
    question_service._wipe_assessment_questions_and_dependents(db_session, assessment.id)
    db_session.commit()
    db_session.refresh(klass)
    assert klass.strength == 0
    counts = stats_service.course_counts(db_session, [course.id])
    assert counts[course.id]["student_count"] == 0


def test_quiz_unprinted_co_tags_are_stripped():
    raw_content_no_cos = b"Quiz 1\nQuestion 1. Explain hashing.\nQuestion 2. Define trees."
    extracted = [
        {"question_no": "Q1", "text": "Explain hashing.", "marks": 5, "co_ids": ["CO1"]},
        {"question_no": "Q2", "text": "Define trees.", "marks": 5, "co_ids": ["CO1"]},
    ]

    _strip_quiz_unprinted_cos(raw_content_no_cos, extracted)
    assert extracted[0]["co_ids"] == []
    assert extracted[1]["co_ids"] == []

    # Paper with explicit CO tag printed
    raw_content_with_co2 = b"Quiz 1\nQuestion 1. Explain hashing. [CO2]\nQuestion 2. Define trees."
    extracted_with_cos = [
        {"question_no": "Q1", "text": "Explain hashing.", "marks": 5, "co_ids": ["CO2"]},
        {"question_no": "Q2", "text": "Define trees.", "marks": 5, "co_ids": ["CO1"]},
    ]
    _strip_quiz_unprinted_cos(raw_content_with_co2, extracted_with_cos)
    assert extracted_with_cos[0]["co_ids"] == ["CO2"]
    assert extracted_with_cos[1]["co_ids"] == []


def test_display_name_removed_from_schemas():
    c_create = CourseCreate(code="CS303", name="Design and Analysis of Algorithms", abbreviation="DAA")
    assert "display_name" not in c_create.model_dump()

    c_update = CourseUpdate(name="Algorithms")
    assert "display_name" not in c_update.model_dump(exclude_unset=True)

    cl_create = ClassCreate(academic_year="2025-26", class_name="Division A", abbreviation="Div-A")
    assert "display_name" not in cl_create.model_dump()

    cl_update = ClassUpdate(class_name="Division B")
    assert "display_name" not in cl_update.model_dump(exclude_unset=True)
