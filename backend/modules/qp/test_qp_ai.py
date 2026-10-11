import json
import logging
import sys
from pathlib import Path

# Same sys.path trick as test_cp_ai.py so absolute imports
# (modules.qp.xxx, shared.xxx) resolve regardless of where this is run from.
BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))

from modules.qp.qp_service import process_qp
from modules.qp.qp_validator import validate_qp

logger = logging.getLogger(__name__)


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


def main():

    pdf_path = Path(PDF_PATH)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"File not found:\n{pdf_path}"
        )

    logger.info("Reading PDF: %s", pdf_path.name)

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    logger.info("Running QP Parser...")

    result = process_qp(
        content=pdf_bytes,
        filename=pdf_path.name,
        validated_cos=[
            {"id": "CO1", "description": "Sample CO 1"},
            {"id": "CO2", "description": "Sample CO 2"},
        ],
    )

    logger.info("QP Parsing complete. Result keys: %s", list(result.keys()) if isinstance(result, dict) else len(result))

    with open("qp_ai_output.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4, ensure_ascii=False)

    logger.info("Saved output to qp_ai_output.json")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    main()
