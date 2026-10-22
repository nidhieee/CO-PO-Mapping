from modules.cp.prompts.metadata_prompt import build_metadata_prompt
from modules.cp.prompts.co_prompt import build_co_prompt
from modules.cp.prompts.po_prompt import build_po_prompt, extract_po_pso_candidates
from modules.cp.prompts.mapping_prompt import build_mapping_prompt
from modules.cp.prompts.assessment_prompt import build_assessment_prompt
from modules.cp.llm_client import generate_json
from modules.cp.cp_schema import CoursePolicySchema
from modules.cp.assessment_co_map import read_assessment_co_table
from modules.cp.scheme_table import read_scheme_table
from modules.cp.po_text import read_pos
from modules.cp.mapping_table import read_mapping_table


def _drop_empty(items: list) -> list:
    """Removes placeholder entries like {'id': '', 'description': ''} that
    the model sometimes emits instead of an empty list."""
    return [
        item for item in items
        if item.get("id", "").strip() or item.get("description", "").strip()
    ]


def _drop_empty_assessment(items: list) -> list:
    """Removes placeholder entries like {'assessment_type': '', 'weightage': '', 'rules': ''} that
    the model sometimes emits instead of an empty list."""
    return [
        item for item in items
        if item.get("assessment_type", "").strip() or item.get("weightage", "").strip() or item.get("rules", "").strip()
    ]


# --------------------------------------------------------------------------
# JSON Schemas for Ollama's structured-output `format` field.
#
# IMPORTANT: Ollama's `format` field enforces an actual JSON Schema (type,
# properties, required, additionalProperties, ...) via constrained decoding.
# It is NOT a "fill in this example" template. The previous version of this
# file passed example-shaped dicts (e.g. {"co_po_mapping": {"CO1": {"PO1": 0}}})
# as if they were schemas. For the mapping call in particular, that fixed
# literal key structure gave the constrained decoder nowhere else to go, and
# the model would sometimes just echo the example back unchanged instead of
# extracting real data - which is exactly the failure observed in testing.
#
# Real schemas below use additionalProperties for the dynamic CO/PO/PSO keys,
# so the model is free to emit any CO/PO id as a key while still being
# constrained to the correct shape and value types.
# --------------------------------------------------------------------------

_ID_DESC_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "description": {"type": "string"}
    },
    "required": ["id", "description"]
}

METADATA_SCHEMA = {
    "type": "object",
    "properties": {
        "metadata": {
            "type": "object",
            "properties": {
                "course_name": {"type": "string"},
                "course_abbreviation": {"type": "string"},
                "course_code": {"type": "string"},
                "department": {"type": "string"},
                "program": {"type": "string"},
                "semester": {"type": "string"},
                "credits": {"type": "string"},
                "academic_year": {"type": "string"},
                "regulation": {"type": "string"}
            },
            "required": [
                "course_name", "course_abbreviation", "course_code",
                "department", "program", "semester", "credits",
                "academic_year", "regulation"
            ]
        }
    },
    "required": ["metadata"]
}

CO_SCHEMA = {
    "type": "object",
    "properties": {
        "course_outcomes": {
            "type": "array",
            "items": _ID_DESC_ITEM_SCHEMA
        }
    },
    "required": ["course_outcomes"]
}

PO_SCHEMA = {
    "type": "object",
    "properties": {
        "program_outcomes": {
            "type": "array",
            "items": _ID_DESC_ITEM_SCHEMA
        },
        "program_specific_outcomes": {
            "type": "array",
            "items": _ID_DESC_ITEM_SCHEMA
        }
    },
    "required": ["program_outcomes", "program_specific_outcomes"]
}

MAPPING_SCHEMA = {
    "type": "object",
    "properties": {
        "co_po_mapping": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "additionalProperties": {"type": "integer"}
            }
        }
    },
    "required": ["co_po_mapping"]
}

_ASSESSMENT_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "assessment_type": {"type": "string"},
        "weightage": {"type": "string"},
        "rules": {"type": "string"}
    },
    "required": ["assessment_type", "weightage", "rules"]
}

ASSESSMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "assessment_scheme": {
            "type": "array",
            "items": _ASSESSMENT_ITEM_SCHEMA
        }
    },
    "required": ["assessment_scheme"]
}


def parse_cp_ai(extracted_data: dict, progress=None) -> dict:
    """AI-based Course Policy parser using independent extraction tasks.

    `progress`, if given, is called with the name of each step as it starts.
    """
    report = progress or (lambda step: None)

    raw_text = extracted_data.get("raw_text", "")
    tables = extracted_data.get("tables", [])

    report("Course details")
    metadata_result = generate_json(
        prompt=build_metadata_prompt(raw_text),
        schema=METADATA_SCHEMA
    )

    report("Course outcomes")
    co_result = generate_json(
        prompt=build_co_prompt(raw_text),
        schema=CO_SCHEMA
    )

    report("Program outcomes")
    po_candidates = extract_po_pso_candidates(raw_text)
    # The POs read from the text by code (M3.5, DEC-114): a clean run PO1..POn
    # (n >= 6) skips the LLM call. PSOs stay as before: the PSO regex
    # (without the LLM call, a PSO list it is not confident about is empty)
    text_pos = read_pos(raw_text)

    if text_pos:
        po_result = {
            "program_outcomes": text_pos,
            "program_specific_outcomes": (
                po_candidates["program_specific_outcomes"] if po_candidates["pso_confident"] else []
            ),
        }
    elif po_candidates["po_confident"] and po_candidates["pso_confident"]:
        # Both found as a real, contiguous numbered list - no need to risk
        # an LLM call for something already reliably extracted.
        po_result = {
            "program_outcomes": po_candidates["program_outcomes"],
            "program_specific_outcomes": po_candidates["program_specific_outcomes"],
        }
    else:
        # At least one of PO/PSO wasn't a confident regex match (e.g. this
        # document's PSOs have no real definition list at all, only bare
        # column headers) - fall back to the LLM prompt for whichever part
        # regex couldn't confidently resolve, and keep the regex result for
        # whichever part it was confident about.
        llm_po_result = generate_json(
            prompt=build_po_prompt(raw_text),
            schema=PO_SCHEMA
        )
        po_result = {
            "program_outcomes": (
                po_candidates["program_outcomes"] if po_candidates["po_confident"]
                else llm_po_result.get("program_outcomes", [])
            ),
            "program_specific_outcomes": (
                po_candidates["program_specific_outcomes"] if po_candidates["pso_confident"]
                else llm_po_result.get("program_specific_outcomes", [])
            ),
        }

    report("CO-PO mapping")
    # The mapping table read by code (M3.5, DEC-114): row offsets corrected,
    # L / M / H and digits read with the document's legend (a reversed
    # legend converted to 3 = High); the LLM only when no table is read
    mapping_table = read_mapping_table(tables, raw_text)
    if mapping_table is not None:
        mapping_result = {"co_po_mapping": mapping_table["co_po_mapping"]}
    else:
        mapping_result = generate_json(
            prompt=build_mapping_prompt(raw_text, tables),
            schema=MAPPING_SCHEMA
        )

    report("Assessment scheme")
    # The evaluation-scheme table, read by code (M3.4, DEC-113): one row per
    # printed component with its group; the LLM only when no table is found
    scheme_table = read_scheme_table(tables, raw_text)
    if scheme_table is not None:
        assessment_result = {"assessment_scheme": scheme_table["rows"]}
    else:
        assessment_result = generate_json(
            prompt=build_assessment_prompt(raw_text),
            schema=ASSESSMENT_SCHEMA
        )
    # The "Assessments and Mapping to Course Outcomes" table (M2.4): read
    # deterministically from the tables already extracted, no LLM call
    assessment_co_table = read_assessment_co_table(tables)

    merged = {
        "metadata": metadata_result.get("metadata", {}),
        "course_outcomes": _drop_empty(co_result.get("course_outcomes", [])),
        "program_outcomes": _drop_empty(po_result.get("program_outcomes", [])),
        "program_specific_outcomes": _drop_empty(po_result.get("program_specific_outcomes", [])),
        "co_po_mapping": mapping_result.get("co_po_mapping", {}),
        "assessment_scheme": _drop_empty_assessment(assessment_result.get("assessment_scheme", []))
    }

    validated = CoursePolicySchema.model_validate(merged)

    return {
        "metadata": validated.metadata.model_dump(),
        "course_outcomes": [co.model_dump() for co in validated.course_outcomes],
        "program_outcomes": [po.model_dump() for po in validated.program_outcomes],
        "program_specific_outcomes": [pso.model_dump() for pso in validated.program_specific_outcomes],
        "co_po_mapping": validated.co_po_mapping,
        # A row read from the table carries its "group" (M3.4); an LLM row has none
        "assessment_scheme": [a.model_dump(exclude_none=True) for a in validated.assessment_scheme],
        # Where the POs and the mapping came from (M3.5): "text" / "table" or "llm"
        "program_outcomes_source": "text" if text_pos else ("regex" if po_candidates["po_confident"] else "llm"),
        "mapping_source": (
            {"source": "table", "page": mapping_table["page"]} if mapping_table is not None else {"source": "llm"}
        ),
        # How the mapping's levels read: {"status": "standard" | "reversed" |
        # "missing" | "letters", "text": the legend as printed}; None from the LLM
        "mapping_legend": mapping_table["legend"] if mapping_table is not None else None,
        # Where the scheme came from: {"source": "table", "page"} or {"source": "llm"}
        "assessment_scheme_source": (
            {"source": "table", "page": scheme_table["page"]} if scheme_table is not None else {"source": "llm"}
        ),
        # [{"component", "co_numbers", "page"}] or None
        "assessment_co_table": assessment_co_table
    }