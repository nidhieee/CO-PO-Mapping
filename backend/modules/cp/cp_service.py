from modules.cp.cp_extractor import extract_cp
from modules.cp.cp_parser_ai import parse_cp_ai
from modules.cp.cp_validator import validate_cp


def process_cp(content: bytes, filename: str, progress=None) -> dict:
    """
    Orchestrate the CP pipeline: extract → parse (AI) → validate.

    Returns:
        {
            "parsed_data": {...},
            "validation": {...}
        }

    `progress`, if given, is called with the name of each step as it starts.
    """
    if progress:
        progress("Reading PDF")
    extracted_data = extract_cp(content, filename)
    if not (extracted_data.get("raw_text") or "").strip():
        # Never ask the LLM about an empty text (M3.6)
        from services.errors import ParsingFailureError
        from services.upload_security import PDF_PROBLEM_MESSAGES

        raise ParsingFailureError(PDF_PROBLEM_MESSAGES["no_text"])
    parsed_data = parse_cp_ai(extracted_data, progress=progress)
    validation_data = validate_cp(parsed_data)
    
    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }
