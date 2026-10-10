import json
import sys
from pathlib import Path

# Make sure `backend/` is on sys.path so absolute imports like
# `modules.cp.cp_extractor` resolve correctly no matter where this
# script is invoked from (matches how main.py/uvicorn import things).
BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))

from modules.cp.cp_extractor import extract_cp
from modules.cp.cp_parser_ai import parse_cp_ai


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

    print("=" * 60)
    print("Reading PDF...")
    print("=" * 60)

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    extracted_data = extract_cp(
        content=pdf_bytes,
        filename=pdf_path.name
    )

    print("Text Length :", len(extracted_data["raw_text"]))
    print("Pages       :", len(extracted_data["pages"]))
    print("Tables      :", len(extracted_data["tables"]))
    print()

    print("=" * 60)
    print("Running AI Parser...")
    print("=" * 60)

    result = parse_cp_ai(extracted_data)

    print()

    print("=" * 60)
    print("AI OUTPUT")
    print("=" * 60)

    print(json.dumps(result, indent=4, ensure_ascii=False))

    with open("cp_ai_output.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4, ensure_ascii=False)

    print()
    print("Saved to cp_ai_output.json")


if __name__ == "__main__":
    main()