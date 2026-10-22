import json
import re

from modules.qp.llm_client import generate_json
from modules.qp.qp_schema import QPResponse


# --------------------------------------------------------------------------
# Real JSON Schema for Ollama's `format` field (type/properties/required),
# not an example-shaped dict - see llm_client.py's generate_json docstring
# for why that distinction matters.
# --------------------------------------------------------------------------
QP_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question_no": {"type": "string"},
                    "text": {"type": "string"},
                    "marks": {"type": ["number", "null"]},
                    "section": {"type": ["string", "null"]},
                    "is_compulsory": {"type": ["boolean", "null"]},
                    "choice_group": {"type": ["string", "null"]},
                    "co_ids": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["question_no", "text", "marks", "section", "is_compulsory", "choice_group", "co_ids"]
            }
        }
    },
    "required": ["questions"]
}


def build_qp_prompt(raw_text: str, validated_cos: list[dict] | None = None) -> str:
    """Builds the prompt for extracting questions, marks, and (if present)
    CO tags from a Question Paper document of arbitrary format.

    Question papers are free-form human writing - faculty number questions
    differently (Q1, 1), 1., 1(a)(i)...), state marks differently ([5],
    (5 Marks), Marks: 5), and tag COs differently (CO1, CO-1, (CO1), or not
    at all). Unlike the CO-PO matrix in the cp module (which follows one
    real structural convention across universities and was correctly moved
    to deterministic Python extraction), there is no single true structure
    here to write reliable regex against - which is exactly the kind of
    layout variation an LLM handles better than an ever-growing pattern list.
    """

    # Neutral example (M3.2): no CO in it, so an untagged question is not
    # defaulted to the example's CO. Only scorable items: the headings come
    # from the deterministic post-pass (qp_text_rules), not the model, which
    # keeps the output (and the time) short.
    schema_example = {
        "questions": [
            {"question_no": "Q1(a)", "text": "Explain the software development lifecycle.", "marks": 5, "co_ids": []},
        ]
    }

    valid_co_context = ""
    if validated_cos:
        valid_ids = [str(co.get("id", "")).strip() for co in validated_cos if str(co.get("id", "")).strip()]
        valid_co_context = f"\nValid CO ids for this class (approved by CP): {', '.join(valid_ids) if valid_ids else 'None'}\n"

    return f"""
You are an AI system that extracts individual questions from an academic Question Paper document.

Your task is to list every scorable question or sub-question of the paper (each item that carries its own marks), with its marks and any Course Outcome (CO) tag written next to it. Do not list headings that only group sub-parts.

Field definitions:
- question_no: the item's number exactly as printed, in the form "Q1", "Q1(a)", "Q1(a)(i)" (a paper printing "Q1.) a.) i)" gives "Q1(a)(i)"). Keep every level; never skip or merge one.
- text: the item's own text, excluding marks and CO / BL tags.
- marks: the marks printed for this item, as a number (e.g. 5, 2.5, 0.5). If no marks can be found, use null - do NOT guess.
- section: the section label if the paper has explicit sections such as "Section A"; otherwise null.
- is_compulsory: true if the paper says the question is compulsory, false if it is optional (in an "attempt any N" choice), otherwise null.
- choice_group: the same label on every question of an internal-choice group (e.g. "attempt any 2 of Q2-Q4"); otherwise null.
- co_ids: the Course Outcome ids EXACTLY AS WRITTEN next to this item (e.g. ["CO-1"]).

CRITICAL RULE ON co_ids - READ CAREFULLY:
Only include a CO id in co_ids if it is LITERALLY WRITTEN in the document text at or near that question (e.g. "CO1", "CO-2", "[CO3]", "CO 1, CO 2").
Do NOT infer, guess, or assign a CO based on what the question is asking about, its topic, or its similarity to a Course Outcome description.
Do not assign a CO id that is not written in the source text, even if it appears in the valid CO list below.
If a question has no CO tag written anywhere near it in the source, its co_ids MUST be an empty list []. An empty list is the CORRECT and EXPECTED output for an untagged question - it is not a failure, and fabricating a plausible-looking CO tag for an untagged question is a serious error.

Valid CO ids for this class (approved by CP): {valid_co_context if validated_cos else 'Not provided'}

Other rules:
1. Return every item that carries marks, in the order they appear, including the last sub-part of each group. Do not return a heading (e.g. "Q1" or "Q1(a)") whose marks are carried by its sub-parts.
2. Different notations may represent marks (e.g. "[5]", "(5 Marks)", "Marks: 5", "5M") or CO tags (e.g. "CO1", "CO-1", "(CO1)", "CO 1") - recognize the semantic meaning regardless of exact formatting/punctuation.
3. If a question has multiple CO tags written together (e.g. "CO1, CO2"), include all of them in its co_ids list.
4. If the paper has explicit sections, determine the section for each question from the source text; otherwise null.
5. If the paper says "attempt any N of M" or similar, give every question of that choice the same choice_group label.
6. Keep the output compact: only the fields shown, no extra fields, no prose.
7. Do not extract instructions, headers, course metadata, or any content that is not itself a question.
8. Do not include markdown, explanations, or summaries.
9. Return exactly one JSON object matching this shape (values below are illustrative only):

{json.dumps(schema_example, indent=2)}

==================== DOCUMENT ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY the JSON structure described above.
"""


def _normalize_co_id(raw_id: str) -> str:
    """Normalizes a CO id to the same canonical form the cp module already
    uses (e.g. 'CO1', no hyphen/space) - e.g. 'CO-1', 'CO 1', 'co1' all
    become 'CO1'.

    This matters beyond cosmetics: qp's co_ids and cp's co_po_mapping keys
    have to match exactly for the CO->PO lookup to work at all. The model
    is deliberately instructed to extract CO tags verbatim from the source
    (safest for accuracy - it should transcribe, not reformat), so
    normalization happens here in code instead, the same way PO/PSO labels
    were normalized in cp's mapping_prompt.py.
    """
    text = str(raw_id).strip()
    m = re.fullmatch(r"CO\s*-?\s*(\d+)", text, re.IGNORECASE)
    if m:
        return f"CO{m.group(1)}"
    return text





def parse_qp_ai(extracted_data: dict, validated_cos: list[dict] | None = None, progress=None) -> dict:
    """LLM-based Question Paper parser.

    Deliberately does not attempt CO inference for untagged questions -
    the model is explicitly instructed to leave co_ids empty rather than
    guess, matching the confirmed design: missing CO tags are filled in by
    faculty via a manual tick-table, never by an LLM guess.

    `progress`, if given, is called with the name of each step as it starts.
    """
    report = progress or (lambda step: None)
    raw_text = extracted_data.get("raw_text", "")

    report("Questions")

    result = generate_json(
        prompt=build_qp_prompt(raw_text, validated_cos=validated_cos),
        schema=QP_SCHEMA
    )

    validated = QPResponse.model_validate(
        {"questions": result.get("questions", [])}
    )

    report("CO tags")
    questions = [q.model_dump() for q in validated.questions]
    for q in questions:
        q["co_ids"] = [_normalize_co_id(c) for c in q.get("co_ids", [])]

    return {
        "questions": questions
    }