import io
import os
import sys
import uuid
from typing import Any

import openpyxl
import pytest

# Ensure backend root is on sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import SessionLocal
from models import (
    Assessment,
    Class,
    Course,
    CourseOutcome,
    CoursePolicy,
    Question,
    QuestionCOMapping,
)
from modules.marks.marks_extractor import extract_marks_sheet
from modules.marks.marks_normalizer import is_question_label, normalize_question_id
from modules.marks.marks_parser import parse_marks
from modules.marks.marks_service import process_marks
from services.attainment_calc_service import run_and_persist_attainment
from services.errors import ParsingFailureError
from services.marks_upload_service import process_and_persist_marks_upload


def make_excel_bytes(rows: list[list[Any]], sheet_name: str = "Sheet1") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ══════════════════════════════════════════════════════════════════════════════
# 1. B-01: Sub-part header detection & single letter names / Div columns
# ══════════════════════════════════════════════════════════════════════════════

def test_b01_students_named_a_or_div_column_import():
    """
    B-01: A row is a sub-part header only if its student-ID cell is empty AND
    at least half of question columns hold sub-part labels (a-h, i-v).
    Students named 'A' or with Div = 'A'/'B' must import and not be lost.
    """
    rows = [
        ["Roll No", "Student Name", "Div", "Q1", "Q2"],
        ["101", "A", "A", 8, 9],
        ["102", "Bob", "A", 7, 8],
        ["103", "Charlie", "B", 9, 10],
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")

    assert extracted["header_rows_used"] == [0]
    assert extracted["data_start_row"] == 1
    assert extracted["total_rows"] == 3

    parsed = parse_marks(extracted)
    assert len(parsed["students"]) == 3
    assert parsed["students"][0]["identifier"] == "101"
    assert parsed["students"][0]["name"] == "A"
    assert parsed["students"][1]["identifier"] == "102"
    assert parsed["students"][2]["identifier"] == "103"


def test_b01_genuine_subpart_header_is_recognized():
    """A real multi-row header with sub-parts a, b under Q1, Q2 is detected."""
    rows = [
        ["Roll No", "Student Name", "Q1", "Q1", "Q2", "Q2"],
        [None, None, "a", "b", "a", "b"],
        ["101", "Alice", 4, 5, 4, 5],
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")

    assert extracted["header_rows_used"] == [0, 1]
    assert extracted["data_start_row"] == 2

    parsed = parse_marks(extracted)
    assert len(parsed["students"]) == 1
    assert parsed["students"][0]["identifier"] == "101"
    assert [q["question_id"] for q in parsed["questions"]] == ["1(a)", "1(b)", "2(a)", "2(b)"]


# ══════════════════════════════════════════════════════════════════════════════
# 2. B-02: Skip ID-less rows, detect Max Marks, and total rows invariant
# ══════════════════════════════════════════════════════════════════════════════

def test_b02_skip_idless_and_max_marks_row_and_total_data_rows_invariant():
    """
    B-02:
    - Skip rows with no student ID and no marks, and report them ('Row 7 skipped: no student ID').
    - Detect 'Max Marks' row (first cell matches /max/i): don't import as student.
    - Check its values against each question's max_marks and warn on mismatch.
    - Reject only rows that have marks but no ID.
    - Invariant: imported rows + reported skipped rows == total data rows.
    """
    rows = [
        ["Roll No", "Name", "Q1", "Q2"],          # Excel Row 1 (Header)
        ["Max Marks", None, 10, 10],              # Excel Row 2 (Max Marks)
        ["101", "Alice", 8, 9],                   # Excel Row 3 (Student 1)
        [None, None, None, None],                 # Excel Row 4 (Blank spacer)
        ["102", "Bob", 7, 8],                     # Excel Row 5 (Student 2)
        [None, "Teacher Signature", None, None],   # Excel Row 6 (Footer with no ID and no marks)
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")
    total_data_rows = extracted["total_rows"]  # 5 rows
    assert total_data_rows == 5

    parsed = parse_marks(extracted)
    imported_students = parsed["students"]
    skipped_rows = parsed["skipped_rows"]

    # 1. 'Max Marks' is not imported as a student
    assert len(imported_students) == 2
    assert [s["identifier"] for s in imported_students] == ["101", "102"]

    # 2. Invariant: imported rows + reported skipped rows == total data rows
    assert len(imported_students) + len(skipped_rows) == total_data_rows

    # 3. Reported skipped rows contain explicit row numbers
    assert any("Row 2 skipped: max marks" in msg for msg in skipped_rows)
    assert any("Row 4 skipped: no student ID" in msg for msg in skipped_rows)
    assert any("Row 6 skipped: no student ID" in msg for msg in skipped_rows)


def test_b02_reject_row_with_marks_but_no_student_id():
    """Reject only rows that have marks but no student ID."""
    rows = [
        ["Roll No", "Name", "Q1", "Q2"],
        ["101", "Alice", 8, 9],
        [None, None, 7, 8],  # Row 3: Has marks, but no ID
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")
    parsed = parse_marks(extracted)

    assert len(parsed["rows_with_marks_no_id"]) == 1
    assert parsed["rows_with_marks_no_id"][0]["excel_row"] == 3


# ══════════════════════════════════════════════════════════════════════════════
# 3. B-05: ONE shared normalize_question_id & headers without leading Q
# ══════════════════════════════════════════════════════════════════════════════

def test_b05_shared_normalize_question_id():
    """
    B-05: strip 'Q'/'Q.', spaces, dots, case:
    '1(a)', 'Q.1(a)', 'q1 (a)', '1a', 'Q1(a)' all match ('1(a)').
    '1', 'Q1', 'Q.1', 'q 1' all match ('1').
    '2(a)', 'Q2(a)', '2a' all match ('2(a)').
    """
    assert normalize_question_id("1(a)") == "1(a)"
    assert normalize_question_id("Q.1(a)") == "1(a)"
    assert normalize_question_id("q1 (a)") == "1(a)"
    assert normalize_question_id("1a") == "1(a)"
    assert normalize_question_id("Q1(a)") == "1(a)"
    assert normalize_question_id("Q1.a") == "1(a)"

    assert normalize_question_id("1") == "1"
    assert normalize_question_id("Q1") == "1"
    assert normalize_question_id("Q.1") == "1"
    assert normalize_question_id("q 1") == "1"

    assert normalize_question_id("2(a)") == "2(a)"
    assert normalize_question_id("Q2(a)") == "2(a)"
    assert normalize_question_id("2a") == "2(a)"


def test_b05_headers_without_leading_q_are_recognized():
    """Marks headers without a leading Q ('1', '2(a)') are recognized."""
    assert is_question_label("1") is True
    assert is_question_label("2(a)") is True
    assert is_question_label("1(a)") is True

    rows = [
        ["Roll No", "Name", "1", "2(a)", "2(b)"],
        ["101", "Alice", 5, 4, 5],
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")
    col_norm_ids = [c["normalized_id"] for c in extracted["column_map"]]
    assert col_norm_ids == ["1", "2(a)", "2(b)"]


# ══════════════════════════════════════════════════════════════════════════════
# 4. B-06: Whole question marks column & calculation parent fallback
# ══════════════════════════════════════════════════════════════════════════════

def test_b06_whole_question_column_stored_and_parent_fallback():
    """
    B-06: A marks column for a whole question (e.g. 'Q1' when the paper has Q1(a), Q1(b))
    is stored, and the calculation uses it as the parent total (existing fallback)
    in the saved-data flow.
    """
    db = SessionLocal()
    try:
        # Create course, class, course_policy, CO
        course = Course(code=f"CS_{uuid.uuid4().hex[:6]}", name="Algorithms")
        db.add(course)
        db.flush()

        cls = Class(course_id=course.id, class_name="CE-A", academic_year="2026", semester="5", division="A")
        db.add(cls)
        db.flush()

        cp = CoursePolicy(
            class_id=cls.id,
            academic_year="2026",
            course_name="Algorithms",
            course_code=course.code,
            status="APPROVED",
        )
        db.add(cp)
        db.flush()

        co1 = CourseOutcome(course_policy_id=cp.id, class_id=cls.id, code="CO1", description="Understand")
        db.add(co1)
        db.flush()

        assessment = Assessment(
            class_id=cls.id,
            name="Midterm",
            type="EXAM",
            status="PUBLISHED",
            total_marks=10,
        )
        db.add(assessment)
        db.flush()

        # Paper has Q1(a) (max 5) and Q1(b) (max 5), both mapped to CO1
        q1a = Question(
            assessment_id=assessment.id,
            class_id=cls.id,
            question_no="Q1(a)",
            max_marks=5,
            display_order=0,
        )
        q1b = Question(
            assessment_id=assessment.id,
            class_id=cls.id,
            question_no="Q1(b)",
            max_marks=5,
            display_order=1,
        )
        db.add_all([q1a, q1b])
        db.flush()

        db.add(QuestionCOMapping(question_id=q1a.id, co_id=co1.id, class_id=cls.id))
        db.add(QuestionCOMapping(question_id=q1b.id, co_id=co1.id, class_id=cls.id))
        db.flush()

        # Marks workbook has a whole question column "Q1" (not Q1(a), Q1(b))
        rows = [
            ["Roll No", "Student Name", "Q1"],
            ["101", "Alice", 8],
            ["102", "Bob", 6],
        ]
        content = make_excel_bytes(rows)

        marks_upload, validation = process_and_persist_marks_upload(
            db, assessment_id=assessment.id, content=content, filename="marks.xlsx"
        )
        assert marks_upload is not None
        assert validation["marks_persisted"] == 2

        # Verify parent Q1 was stored and linked to student marks
        calc = run_and_persist_attainment(db, assessment_id=assessment.id, marks_upload_id=marks_upload.id)
        assert calc.status == "COMPLETED"
        assert len(calc.question_attainments) > 0
    finally:
        db.rollback()
        db.close()


# ══════════════════════════════════════════════════════════════════════════════
# 5. B-09: 0 <= mark <= question max & cell reference reporting
# ══════════════════════════════════════════════════════════════════════════════

def test_b09_marks_outside_range_rejected_with_cell_references():
    """
    B-09: Every mark must be 0 <= mark <= question max; otherwise reject with
    cell references (e.g. 'D12: 99 is above max 10 for Q2(a)').
    Collect all errors, not just the first.
    """
    db = SessionLocal()
    try:
        course = Course(code=f"CS_{uuid.uuid4().hex[:6]}", name="Software Eng")
        db.add(course)
        db.flush()

        cls = Class(course_id=course.id, class_name="CE-A", academic_year="2026", semester="5", division="A")
        db.add(cls)
        db.flush()

        assessment = Assessment(
            class_id=cls.id,
            name="Quiz",
            type="QUIZ",
            status="PUBLISHED",
            total_marks=10,
        )
        db.add(assessment)
        db.flush()

        q2a = Question(
            assessment_id=assessment.id,
            class_id=cls.id,
            question_no="Q2(a)",
            max_marks=10,
            display_order=0,
        )
        db.add(q2a)
        db.flush()

        # Row 1: Header
        # Row 2..11: Students
        # Row 12: Mark 99 (Col D = 4th column)
        # Row 13..14: Students
        # Row 15: Mark -3 (Col D = 4th column)
        rows = [
            ["Roll No", "Name", "Div", "Q2(a)"],  # Excel Row 1. Col D is Q2(a)
        ]
        # Rows 2 to 11
        for i in range(2, 12):
            rows.append([f"10{i}", f"Student_{i}", "A", 8])
        # Row 12 (D12: 99 is above max 10 for Q2(a))
        rows.append(["1012", "Student_12", "A", 99])
        # Rows 13, 14
        rows.append(["1013", "Student_13", "A", 7])
        rows.append(["1014", "Student_14", "A", 6])
        # Row 15 (D15: -3 is below 0 for Q2(a))
        rows.append(["1015", "Student_15", "A", -3])

        content = make_excel_bytes(rows)

        with pytest.raises(ParsingFailureError) as exc_info:
            process_and_persist_marks_upload(
                db, assessment_id=assessment.id, content=content, filename="marks.xlsx"
            )

        err_msg = str(exc_info.value)
        # Verify cell references and exact messages
        assert "D12: 99 is above max 10 for Q2(a)" in err_msg
        assert "D15: -3 is below 0 for Q2(a)" in err_msg
    finally:
        db.rollback()
        db.close()


# ══════════════════════════════════════════════════════════════════════════════
# 6. B-10: Blank names stay empty, never literal text "nan"
# ══════════════════════════════════════════════════════════════════════════════

def test_b10_blank_names_never_nan():
    """
    B-10: Blank names stay empty, never the text 'nan'.
    """
    rows = [
        ["Roll No", "Name", "Q1"],
        ["101", None, 8],
        ["102", "NaN", 9],
        ["103", "nan", 7],
    ]
    content = make_excel_bytes(rows)
    extracted = extract_marks_sheet(content, "Sheet1")
    parsed = parse_marks(extracted)

    students = parsed["students"]
    assert len(students) == 3
    for s in students:
        assert s["name"] != "nan"
        assert s["name"] != "NaN"
        assert s["name"] == ""


def test_b02_max_marks_mismatch_warning():
    """
    B-02: Check 'Max Marks' row values against each question's max_marks and warn on mismatch.
    """
    db = SessionLocal()
    try:
        course = Course(code=f"CS_{uuid.uuid4().hex[:6]}", name="Networks")
        db.add(course)
        db.flush()

        cls = Class(course_id=course.id, class_name="CE-A", academic_year="2026", semester="5", division="A")
        db.add(cls)
        db.flush()

        assessment = Assessment(
            class_id=cls.id,
            name="Test Assessment",
            type="EXAM",
            status="PUBLISHED",
            total_marks=20,
        )
        db.add(assessment)
        db.flush()

        q1 = Question(
            assessment_id=assessment.id,
            class_id=cls.id,
            question_no="Q1",
            max_marks=10,
            display_order=0,
        )
        db.add(q1)
        db.flush()

        # Sheet provides Max Marks = 15 for Q1 (mismatch with question's max_marks = 10)
        rows = [
            ["Roll No", "Name", "Q1"],
            ["Max Marks", None, 15],
            ["101", "Alice", 8],
        ]
        content = make_excel_bytes(rows)

        upload, validation = process_and_persist_marks_upload(
            db, assessment_id=assessment.id, content=content, filename="marks.xlsx"
        )
        assert upload is not None
        assert any("Max marks mismatch for Q1: sheet has 15.0, expected 10" in w for w in validation["max_marks_warnings"])
    finally:
        db.rollback()
        db.close()
