from shared.excel_utils import extract_excel
from modules.marks.marks_parser import parse_marks
from modules.marks.marks_validator import validate_marks

def process_marks(content: bytes, filename: str) -> dict:
    extracted_data = extract_excel(content)
        
    parsed_data = parse_marks(extracted_data)
    validation_data = validate_marks(parsed_data)
    
    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }
