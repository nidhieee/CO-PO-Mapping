from shared.pdf_utils import extract_pdf_text

from modules.qp.qp_parser import parse_qp
from modules.qp.qp_validator import validate_qp


def process_qp(
    content: bytes,
    filename: str
) -> dict:

    extracted_data = (
        extract_pdf_text(
            content
        )
    )

    parsed_data = parse_qp(
        extracted_data
    )

    validation_data = validate_qp(
        parsed_data
    )

    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }