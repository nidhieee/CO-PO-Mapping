from modules.cp.cp_extractor import extract_cp
from modules.cp.cp_parser import parse_cp
from modules.cp.cp_validator import validate_cp


def process_cp(content: bytes, filename: str) -> dict:
    """
    Orchestrate the CP pipeline: extract → parse → validate.
    
    Returns:
        {
            "parsed_data": {...},
            "validation": {...}
        }
    """
    extracted_data = extract_cp(content, filename)
    parsed_data = parse_cp(extracted_data)
    validation_data = validate_cp(parsed_data)
    
    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }
