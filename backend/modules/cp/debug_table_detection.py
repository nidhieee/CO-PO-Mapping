"""
Diagnostic script — checks what find_co_po_tables() actually detects
in the SQA PDF, without running the full LLM pipeline.

Run this from backend/modules/cp/ the same way you run test_cp_ai.py:
    cd backend\\modules\\cp
    python debug_table_detection.py

It will print:
  1. How many raw tables the extractor pulled from the PDF
  2. The raw content of every table (so we can see the actual cell values,
     including whether PO/PSO headers are split across multiple rows or
     cells in a way _normalize_cell doesn't currently handle)
  3. Whether find_co_po_tables() flagged any of them as the real matrix
  4. The exact tables_text string that would be sent to the LLM
"""

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_ROOT))

from modules.cp.cp_extractor import extract_cp
from modules.cp.prompts.mapping_prompt import (
    find_co_po_tables,
    format_tables,
    _is_co_po_matrix_table,
    _normalize_cell,
)

# Same path as test_cp_ai.py — edit if needed
PDF_PATH = r"C:/Users/MANAV/Downloads/test_cp/Course Policy_SQA_SemVI_AY25-26.pdf"


def main():
    pdf_path = Path(PDF_PATH)
    if not pdf_path.exists():
        raise FileNotFoundError(f"File not found:\n{pdf_path}")

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    extracted_data = extract_cp(content=pdf_bytes, filename=pdf_path.name)
    tables = extracted_data.get("tables", [])

    print("=" * 70)
    print(f"Total table entries extracted: {len(tables)}")
    print("=" * 70)

    for entry in tables:
        page = entry.get("page")
        for t_idx, table in enumerate(entry.get("tables", []), start=1):
            is_matrix = _is_co_po_matrix_table(table)
            print(f"\n--- Page {page}, Table {t_idx} | detected_as_matrix={is_matrix} ---")
            for row in table:
                normalized = [_normalize_cell(c) for c in row]
                print(row, " -> normalized:", normalized)

    print("\n" + "=" * 70)
    print("find_co_po_tables() RESULT")
    print("=" * 70)
    matrix_tables = find_co_po_tables(tables)
    print(f"Matched {len(matrix_tables)} table(s) as the CO-PO matrix.")

    print("\n" + "=" * 70)
    print("EXACT tables_text THAT WOULD BE SENT TO THE LLM")
    print("=" * 70)
    print(format_tables(tables))


if __name__ == "__main__":
    main()