import json
import logging
import sys
from pathlib import Path

# Make sure `backend/` is on sys.path so absolute imports like
# `modules.cp.cp_extractor` resolve correctly no matter where this
# script is invoked from (matches how main.py/uvicorn import things).
BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))

from modules.cp.cp_extractor import extract_cp
from modules.cp.cp_parser_ai import parse_cp_ai

logger = logging.getLogger(__name__)

# =====================================================
# CHANGE THIS TO YOUR COURSE POLICY PDF
# =====================================================

PDF_PATH = r"C:\Users\NIDHI\Desktop\AI based automated CO-PO mapping and calculation system\test_cp\Course Policy_SQA_SemVI_AY25-26.pdf"


def main():
    pdf_path = Path(PDF_PATH)

    if not pdf_path.exists():
        raise FileNotFoundError(
            f"File not found:\n{pdf_path}"
        )

    logger.info("Reading PDF: %s", pdf_path.name)

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    extracted_data = extract_cp(
        content=pdf_bytes,
        filename=pdf_path.name
    )

    logger.info(
        "Extracted text length: %d, pages: %d, tables: %d",
        len(extracted_data["raw_text"]),
        len(extracted_data["pages"]),
        len(extracted_data["tables"]),
    )

    logger.info("Running AI Parser...")
    result = parse_cp_ai(extracted_data)
    logger.info("AI Parsing complete. Result keys: %s", list(result.keys()) if isinstance(result, dict) else type(result))

    with open("cp_ai_output.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4, ensure_ascii=False)

    logger.info("Saved output to cp_ai_output.json")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    main()