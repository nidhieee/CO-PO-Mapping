from shared.pdf_utils import extract_pdf_text

from modules.qp.qp_parser_ai import parse_qp_ai
from modules.qp.qp_validator import validate_qp


def process_qp(
    content: bytes,
    filename: str,
    validated_cos: list[dict] | None = None,
    progress=None,
) -> dict:
    # `progress`, if given, is called with the name of each step as it starts.
    if progress:
        progress("Reading PDF")

    extracted_data = (
        extract_pdf_text(
            content
        )
    )

    parsed_data = parse_qp_ai(
        extracted_data,
        validated_cos=validated_cos,
        progress=progress,
    )

    validation_data = validate_qp(
        parsed_data,
        validated_cos=validated_cos,
    )

    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }
