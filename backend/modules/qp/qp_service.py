from shared.pdf_utils import extract_pdf_text

from modules.qp.qp_parser_ai import parse_qp_ai
from modules.qp.qp_sets import detect_label, split_sets
from modules.qp.qp_text_rules import post_process
from modules.qp.qp_validator import validate_qp


def process_qp(
    content: bytes,
    filename: str,
    validated_cos: list[dict] | None = None,
    progress=None,
) -> dict:
    """Extracts a question paper. `progress`, if given, is called with the
    name of each step as it starts (the first set's steps only, so a PDF
    with several sets reports the same steps).

    A PDF holding several sets (Set A / Set B markers, M2.5) is cut at the
    markers and each set is extracted on its own. Returns the primary set
    (A when there is one, else the first) as `parsed_data` / `validation`,
    and every set as `sets`: [{"label" (None when unknown), "parsed_data",
    "validation"}], primary first.

    Each set's LLM output then goes through the deterministic rules of
    qp_text_rules.post_process (M3.2 / M3.3): missing leaves and headings
    from the numbering, marks / COs / BL levels from the tag lines, and the
    choice rule (`parsed_data["choice_rule"]`, None when the paper states none)."""
    if progress:
        progress("Reading PDF")

    extracted_data = extract_pdf_text(content)
    raw_text = extracted_data.get("raw_text", "") if isinstance(extracted_data, dict) else str(extracted_data or "")
    if not raw_text.strip():
        # Never ask the LLM about an empty text (M3.6)
        from services.errors import ParsingFailureError
        from services.upload_security import PDF_PROBLEM_MESSAGES

        raise ParsingFailureError(PDF_PROBLEM_MESSAGES["no_text"])
    pieces = split_sets(raw_text)
    if len(pieces) == 1:
        pieces = [(detect_label(raw_text, filename), raw_text)]

    sets = []
    for i, (label, text) in enumerate(pieces):
        piece_data = {**extracted_data, "raw_text": text} if isinstance(extracted_data, dict) else {"raw_text": text}
        parsed_data = parse_qp_ai(
            piece_data if len(pieces) > 1 else extracted_data,
            validated_cos=validated_cos,
            progress=progress if i == 0 else None,
        )
        questions, choice_rule = post_process(parsed_data.get("questions") or [], text)
        parsed_data = {**parsed_data, "questions": questions, "choice_rule": choice_rule}
        sets.append({
            "label": label,
            "parsed_data": parsed_data,
            "validation": validate_qp(parsed_data, validated_cos=validated_cos),
        })
    # Set A is the primary when there is one; else the first
    sets.sort(key=lambda s: 0 if s["label"] == "A" else 1)

    return {
        "parsed_data": sets[0]["parsed_data"],
        "validation": sets[0]["validation"],
        "sets": sets,
    }
