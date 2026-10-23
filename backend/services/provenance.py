"""Provenance of extracted rows (T1.2).

Every CO, PO, PSO, CO-PO mapping cell and question keeps a small record of
where its value came from, in a nullable JSONB `provenance` column:

    {"method": "llm" | "regex" | "table" | "manual" | "derived",
     "page": int | None,
     "source_text": str | None,      # at most 500 characters
     "original_value": <the value as first extracted>}

It is stored only: no API response includes it and the UI never shows it.
It exists so later review / audit work (T2.x) can tell an edited value
from the extracted one, and say which step produced it.

Edits through the review APIs (T2.1) set "method" to "manual" and add
"edited_by" (user id) and "edited_at"; `original_value` keeps the value as
first extracted and is never overwritten. A row added by hand starts as
"manual" with original_value None.

The extraction pipeline (modules/cp, modules/qp) does not report which
step produced each value, so `cp_methods` works it out by running the same
deterministic helpers the pipeline uses (PDF text/tables, the PO regex,
the mapping-table reader) on the same file. `page` and `source_text` are
filled only where those helpers know them, otherwise None.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from modules.cp import cp_service as cp_pipeline
from modules.cp.prompts.mapping_prompt import extract_matrix_pairs, find_co_po_tables
from modules.cp.mapping_table import read_mapping_table
from modules.cp.po_text import read_pos
from modules.cp.prompts.po_prompt import extract_po_pso_candidates

logger = logging.getLogger("attainx.api")

METHOD_LLM = "llm"
METHOD_REGEX = "regex"
METHOD_TABLE = "table"
METHOD_MANUAL = "manual"
# A parent question added on save from its sub-parts' numbers (T2.3b)
METHOD_DERIVED = "derived"

SOURCE_TEXT_MAX = 500


def build(
    method: str,
    *,
    original_value: Any = None,
    page: Optional[int] = None,
    source_text: Optional[str] = None,
) -> dict:
    """One provenance record, with `source_text` cut to 500 characters."""
    if source_text is not None:
        source_text = str(source_text)[:SOURCE_TEXT_MAX] or None
    return {
        "method": method,
        "page": page,
        "source_text": source_text,
        "original_value": original_value,
    }


def for_new_row(user) -> dict:
    """Provenance of a row a teacher added by hand (T2.1)."""
    return {**build(METHOD_MANUAL), **_edited_by(user)}


def after_edit(current: Optional[dict], value_before_edit: Any, user) -> dict:
    """Provenance of an existing row after a teacher edited it (T2.1).

    Keeps the record's `original_value` (the value as first extracted), its
    page and source text; only the method becomes "manual". A row saved
    before provenance existed has none: the value it had before this first
    edit is then the best "original" there is."""
    if not current:
        return {**build(METHOD_MANUAL, original_value=value_before_edit), **_edited_by(user)}
    return {**current, "method": METHOD_MANUAL, **_edited_by(user)}


def _edited_by(user) -> dict:
    return {
        "edited_by": str(user.id) if user is not None else None,
        "edited_at": datetime.now(timezone.utc).isoformat(),
    }


def cp_methods(content: bytes, filename: str) -> dict:
    """Which step produced the POs, the PSOs and each mapping cell of this
    Course Policy file.

    Returns {"po_regex": bool, "pso_regex": bool,
             "cells": {(co_code, target_code): {"page": int | None, "raw_value": str}},
             "legend": {"status", "text"} | None}.
    POs read from the text by code (po_text, M3.5) count as regex; the cells
    and the legend come from the mapping table read by code (mapping_table,
    M3.5) when it is read, else from the older matrix helper.
    A cell listed in "cells" was read from the mapping table; any other
    saved cell came from the LLM alone.

    Never raises: provenance is a record on the side, so a problem here
    must not fail an upload whose extraction already succeeded.
    """
    methods: dict = {"po_regex": False, "pso_regex": False, "cells": {}, "legend": None}
    try:
        extracted = cp_pipeline.extract_cp(content, filename) or {}
        candidates = extract_po_pso_candidates(extracted.get("raw_text") or "")
        methods["po_regex"] = bool(read_pos(extracted.get("raw_text") or "")) or bool(candidates.get("po_confident"))
        methods["pso_regex"] = bool(candidates.get("pso_confident"))

        tables = extracted.get("tables") or []
        table = read_mapping_table(tables, extracted.get("raw_text") or "")
        if table is not None:
            methods["legend"] = table["legend"]
            for cell in table["cells"]:
                methods["cells"].setdefault(
                    (cell["co"], cell["target"]), {"page": table["page"], "raw_value": cell["raw_value"]},
                )
            return methods
        for entry in find_co_po_tables(tables):
            # One table at a time, so each cell keeps its own page number
            single = [{"page": entry.get("page"), "tables": [entry["table"]]}]
            for pair in extract_matrix_pairs(single):
                methods["cells"].setdefault(
                    (pair["co"], pair["po"]),
                    {"page": entry.get("page"), "raw_value": pair["raw_value"]},
                )
    except Exception:
        logger.warning("Could not work out extraction methods for %s", filename, exc_info=True)
    return methods


def for_outcome(item: dict, *, from_regex: bool = False) -> dict:
    """Provenance of a CO / PO / PSO as extracted (`item` = {"id", "description"})."""
    original = {"id": item.get("id"), "description": item.get("description")}
    if from_regex:
        # The regex copies the description straight out of the document text
        source_text = f"{item.get('id') or ''} {item.get('description') or ''}".strip()
        return build(METHOD_REGEX, original_value=original, source_text=source_text)
    return build(METHOD_LLM, original_value=original)


def for_mapping_cell(methods: dict, co_code: str, target_code: str, raw_strength: Any) -> dict:
    """Provenance of one CO -> PO/PSO cell. `original_value` is the cell as
    written in the document's table when it was read from there (e.g. "H"),
    otherwise the strength the LLM returned."""
    cell = (methods.get("cells") or {}).get((co_code, target_code))
    if cell is None:
        return build(METHOD_LLM, original_value=raw_strength)
    source_text = f"{co_code}: {target_code} = {cell['raw_value']}"
    legend = methods.get("legend") or {}
    if legend.get("status") == "reversed":
        # The level was flipped to 3 = High (M3.5): quote the document's own legend
        source_text += f" (legend: {legend.get('text') or '1 = High'}; stored as 3 = High)"
    return build(
        METHOD_TABLE,
        original_value=cell["raw_value"],
        page=cell.get("page"),
        source_text=source_text,
    )


def for_question(question: dict) -> dict:
    """Provenance of an extracted question: the LLM's, or "regex" when the
    deterministic post-pass (modules/qp/qp_text_rules.py, M3.2) added it or
    corrected its marks / COs from the printed tag line — then
    original_value holds what the LLM had said."""
    original = {
        "question_no": question.get("question_no"),
        "text": question.get("text"),
        "marks": question.get("marks"),
        "co_ids": list(question.get("co_ids") or []),
    }
    corrected = question.get("llm_original")
    if question.get("source_method") == "regex":
        return build(METHOD_REGEX, original_value=original)
    if isinstance(corrected, dict) and corrected:
        return build(METHOD_REGEX, original_value={**original, **corrected})
    return build(METHOD_LLM, original_value=original)


def for_derived_parent(heading: Optional[dict]) -> dict:
    """Provenance of a parent question added on save because its sub-parts'
    numbers name it (T2.3b); `heading` is what the pipeline returned for it
    without marks, if anything."""
    original = None
    if heading:
        original = {
            "question_no": heading.get("question_no"),
            "text": heading.get("text"),
            "co_ids": list(heading.get("co_ids") or []),
        }
    return build(METHOD_DERIVED, original_value=original)
