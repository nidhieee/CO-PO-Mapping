import json
import sys
from pathlib import Path

# Same sys.path trick as test_cp_ai.py so absolute imports
# (modules.qp.xxx, shared.xxx) resolve regardless of where this is run from.
BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))

from modules.qp.qp_service import process_qp
from modules.qp.qp_validator import validate_qp
from modules.qp.qp_parser_ai import _resolve_question_hierarchy


# =====================================================
# CHANGE THIS TO YOUR QUESTION PAPER PDF
# =====================================================

PDF_PATH = r"C:\Users\MANAV\OneDrive\Desktop\CO-PO-Mapping\test_qp\MTT1_25_A.pdf"


def test_validate_qp_reports_unknown_co_reference():
    parsed_qp = {
        "questions": [
            {
                "question_no": "Q1",
                "text": "Explain a concept.",
                "marks": 5,
                "co_ids": ["CO99"],
            }
        ]
    }

    result = validate_qp(
        parsed_qp,
        validated_cos=[{"id": "CO1", "description": "Sample CO"}],
    )

    assert any("unknown_co_reference" in error for error in result["errors"])


def test_resolve_question_hierarchy_keeps_parent_when_only_parent_has_marks():
    questions = [
        {"question_no": "Q1(a)", "text": "Parent question", "marks": 5},
        {"question_no": "Q1(a)(i)", "text": "Sub-question", "marks": None},
        {"question_no": "Q1(a)(ii)", "text": "Sub-question 2", "marks": None},
    ]

    result = _resolve_question_hierarchy(questions)

    assert [q["question_no"] for q in result] == ["Q1(a)"]


def test_resolve_question_hierarchy_keeps_children_when_parent_has_no_marks():
    questions = [
        {"question_no": "Q1(a)", "text": "Parent question", "marks": None},
        {"question_no": "Q1(a)(i)", "text": "Sub-question", "marks": 2.5},
        {"question_no": "Q1(a)(ii)", "text": "Sub-question 2", "marks": 2.5},
    ]

    result = _resolve_question_hierarchy(questions)

    assert [q["question_no"] for q in result] == ["Q1(a)(i)", "Q1(a)(ii)"]


def test_resolve_question_hierarchy_keeps_children_when_both_levels_have_marks():
    questions = [
        {"question_no": "Q1(a)", "text": "Parent question", "marks": 5},
        {"question_no": "Q1(a)(i)", "text": "Sub-question", "marks": 2.5},
        {"question_no": "Q1(a)(ii)", "text": "Sub-question 2", "marks": 2.5},
    ]

    result = _resolve_question_hierarchy(questions)

    assert [q["question_no"] for q in result] == ["Q1(a)(i)", "Q1(a)(ii)"]


def main():

    pdf_path = Path(PDF_PATH)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"File not found:\n{pdf_path}"
        )

    print("=" * 60)
    print("Reading PDF...")
    print("=" * 60)

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    print("=" * 60)
    print("Running QP Parser...")
    print("=" * 60)

    result = process_qp(
        content=pdf_bytes,
        filename=pdf_path.name,
        validated_cos=[
            {"id": "CO1", "description": "Sample CO 1"},
            {"id": "CO2", "description": "Sample CO 2"},
        ],
    )

    print()
    print("=" * 60)
    print("QP OUTPUT")
    print("=" * 60)

    print(json.dumps(result, indent=4, ensure_ascii=False))

    with open("qp_ai_output.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4, ensure_ascii=False)

    print()
    print("Saved to qp_ai_output.json")


if __name__ == "__main__":
    main()
