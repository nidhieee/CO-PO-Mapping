from shared.pdf_utils import extract_pdf_text
from shared.docx_utils import extract_docx_text
from modules.cp.cp_parser import parse_cp
from modules.cp.cp_validator import validate_cp

def process_cp(content: bytes, filename: str) -> dict:
    if filename.lower().endswith('.docx'):
        extracted_data = extract_docx_text(content)
    else:
        extracted_data = extract_pdf_text(content)
        
    parsed_data = parse_cp(extracted_data)
    validation_data = validate_cp(parsed_data)
    
    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }
