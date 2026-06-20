def parse_marks(extracted_excel: dict) -> dict:
    return {
        "columns": extracted_excel.get("columns", []),
        "rows": extracted_excel.get("rows", [])
    }
