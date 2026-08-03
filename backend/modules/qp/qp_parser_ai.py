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

    schema_example = {
        "questions": [
            {
                "question_no": "Q1",
                "text": "Explain the software development lifecycle.",
                "marks": 5,
                "co_ids": ["CO1"]
            }
        ]
    }

    valid_co_context = ""
    if validated_cos:
        valid_ids = [str(co.get("id", "")).strip() for co in validated_cos if str(co.get("id", "")).strip()]
        valid_co_context = f"\nValid CO ids for this class (approved by CP): {', '.join(valid_ids) if valid_ids else 'None'}\n"

    return f"""
You are an AI system that extracts individual questions from an academic Question Paper document.

Your task is to identify every question (and numbered sub-question, if sub-questions carry their own separate marks) in the document, along with its marks and any Course Outcome (CO) tag that is explicitly written next to it.

Field definitions:
- question_no: the question's own identifier exactly as written in the source (e.g. "Q1", "2", "3(a)", "4(a)(ii)"). Preserve the source's own numbering style - do not invent a different numbering convention.
- text: the full text of the question itself, excluding marks and CO tag annotations.
- marks: the marks allocated to this specific question/sub-question, as a number (e.g. 5, 2.5, 0.5). If no marks value can be found for a question anywhere in the document, use null - do NOT guess or default to a placeholder number.
- section: the section label for the question if the paper explicitly has sections such as "Section A" or "Section B". If the paper does not explicitly indicate sections, use null.
- is_compulsory: true if the source explicitly states the question is compulsory, false if the source explicitly states it is optional, and null if the source does not make that distinction.
- choice_group: a label identifying questions that belong to the same internal-choice group, such as "attempt any 2 of Q3-Q6". If no internal-choice group is indicated, use null. If choice groups exist, tag every question in that group with the same choice_group label exactly as written or clearly normalized from the source text.
- co_ids: a list of Course Outcome identifiers (e.g. ["CO1"], ["CO2","CO3"]) EXACTLY AS WRITTEN next to or near this question in the source text.

CRITICAL RULE ON co_ids - READ CAREFULLY:
Only include a CO id in co_ids if it is LITERALLY WRITTEN in the document text at or near that question (e.g. "CO1", "CO-2", "[CO3]", "CO 1, CO 2").
Do NOT infer, guess, or assign a CO based on what the question is asking about, its topic, or its similarity to a Course Outcome description.
Do not assign a CO id that is not written in the source text, even if it appears in the valid CO list below.
If a question has no CO tag written anywhere near it in the source, its co_ids MUST be an empty list []. An empty list is the CORRECT and EXPECTED output for an untagged question - it is not a failure, and fabricating a plausible-looking CO tag for an untagged question is a serious error.

Valid CO ids for this class (approved by CP): {valid_co_context if validated_cos else 'Not provided'}

Other rules:
1. Extract every scorable question item in the document, in the order they appear. Do not emit parent labels, headings, or container labels as separate questions when their sub-parts are the actual scorable items.
2. Different notations may represent marks (e.g. "[5]", "(5 Marks)", "Marks: 5", "5M") or CO tags (e.g. "CO1", "CO-1", "(CO1)", "CO 1") - recognize the semantic meaning regardless of exact formatting/punctuation.
3. If a question has multiple CO tags written together (e.g. "CO1, CO2"), include all of them in its co_ids list.
4. If the paper has explicit sections, determine the section for each question from the source text. If the paper does not explicitly indicate sections, use null.
5. If the paper contains an "attempt any N of M" or similar internal-choice instruction, identify the group and assign the same choice_group label to every question in that group.
6. RULE ON QUESTION HIERARCHY AND MARKS — READ CAREFULLY:
Some questions are split into sub-parts (e.g. Q1(a) has sub-parts Q1(a)(i), Q1(a)(ii)). For any such group, decide which level to emit using this exact procedure:
   a. If ONLY the parent level (e.g. Q1(a)) has a marks value written in the source, and its sub-parts (Q1(a)(i), Q1(a)(ii), ...) do NOT have their own individual marks anywhere — emit ONLY the parent as a single question. Do not emit the sub-parts as separate entries.
   b. If ONLY the sub-parts (e.g. Q1(a)(i), Q1(a)(ii)) have marks written next to each of them individually, and the parent (Q1(a)) itself has no marks of its own (it may just be a grouping label or a shared instruction line like "each carries 0.5 marks") — emit ONLY the sub-parts as separate questions. Do not emit the parent (Q1(a)) as its own entry.
   c. If BOTH the parent AND its sub-parts have their own explicit marks written in the source — emit ONLY the deepest (most specific/innermost) level that has marks. For example, if Q1(a) has marks AND Q1(a)(i)/Q1(a)(ii) also each have their own marks, emit only Q1(a)(i) and Q1(a)(ii), not Q1(a).
   d. Never emit two entries for the same content at two different levels of the same hierarchy. Every distinct piece of question text and its marks should appear exactly once in the output, at whichever single level (parent OR sub-part) actually carries the real, scorable marks value for that content.
   e. When a parent label and its sub-parts both appear in the source, treat the parent as a heading or grouping label unless it explicitly carries the scorable marks for the content itself. If the parent carries only a shared instruction line or a general statement and the sub-parts have their own marks, choose the sub-parts and omit the parent entirely.
   f. A parent question that merely introduces a set of sub-questions must not be emitted as a separate question entry if the sub-parts are the actual scorable items. The output must contain one entry per scorable question item, not one entry per heading plus one per sub-question.
   g. This is especially important for cases like Q1(a) and Q1(a)(i), Q1(a)(ii), ...: do not emit both the parent heading and the sub-parts for the same question group, because that would double-count the marks in totals.
This applies per question-group independently — one Q1 group might resolve at the parent level while a Q2 group in the same paper resolves at the sub-part level, depending on how that specific group's marks are written in the source.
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


def _resolve_question_hierarchy(questions: list[dict]) -> list[dict]:
    """Collapse duplicated parent/sub-question entries after LLM extraction.

    The parser may emit both a parent question (for example Q1(a)) and its
    sub-parts (Q1(a)(i), Q1(a)(ii)) as separate entries. This function keeps
    the single level that actually carries the scorable marks value.
    """
    if not questions:
        return []

    by_index = {idx: question for idx, question in enumerate(questions)}
    surviving = [False] * len(questions)
    order = []

    def parent_prefix(question_no: str) -> str | None:
        if not question_no:
            return None
        match = re.search(r"(.*?)(?:\([^()]+\))?$", question_no)
        if not match:
            return None
        prefix = match.group(1)
        return prefix if prefix else None

    def direct_parent(question_no: str) -> str | None:
        if not question_no:
            return None
        match = re.search(r"^(.*?)(?:\([^()]+\))+$", question_no)
        if not match:
            return None
        base = match.group(1)
        if not base:
            return None
        return base

    def has_marks(value: object) -> bool:
        return value is not None

    def resolve_group(group_question_nos: list[str]) -> None:
        if not group_question_nos:
            return
        group_indices = [idx for idx in range(len(questions)) if questions[idx].get("question_no") in group_question_nos]
        if not group_indices:
            return
        group_questions = [questions[idx] for idx in group_indices]
        current = [q for q in group_questions if q.get("question_no") in group_question_nos]
        if len(current) != len(group_question_nos):
            return
        parent_question = None
        child_questions = []
        for q in current:
            if q.get("question_no") in group_question_nos and q.get("question_no") in {q.get("question_no") for q in current}:
                pass
        # Determine the representative parent/children relationship using the
        # first question in the group as the parent candidate.
        parent_candidate = None
        for q in current:
            if q.get("question_no") == group_question_nos[0]:
                parent_candidate = q
                break
        if parent_candidate is None:
            return
        parent_no = parent_candidate.get("question_no")
        children = [q for q in current if q.get("question_no") != parent_no]
        parent_marks = parent_candidate.get("marks")
        child_marks = [q.get("marks") for q in children]

        if parent_marks is None and any(has_marks(mark) for mark in child_marks):
            for child in children:
                surviving[questions.index(child)] = True
            surviving[questions.index(parent_candidate)] = False
            return

        if parent_marks is not None and all(mark is None for mark in child_marks):
            surviving[questions.index(parent_candidate)] = True
            for child in children:
                surviving[questions.index(child)] = False
            return

        if parent_marks is not None and any(has_marks(mark) for mark in child_marks):
            surviving[questions.index(parent_candidate)] = False
            for child in children:
                surviving[questions.index(child)] = True
            return

    # Iterate over questions in original order, resolving nested groups from the
    # deepest level upward by looking at each question's parent prefix.
    seen = set()
    for idx, question in enumerate(questions):
        question_no = question.get("question_no")
        if question_no in seen:
            continue
        seen.add(question_no)
        parent = direct_parent(question_no)
        if not parent:
            continue
        children = [q for q in questions if q.get("question_no", "").startswith(parent) and q.get("question_no") != parent]
        if not children:
            continue
        parent_index = next((i for i, q in enumerate(questions) if q.get("question_no") == parent), None)
        if parent_index is None:
            continue
        parent_question = questions[parent_index]
        parent_marks = parent_question.get("marks")
        child_marks = [q.get("marks") for q in children]
        if parent_marks is None and any(has_marks(mark) for mark in child_marks):
            surviving[parent_index] = False
            for child in children:
                child_index = next((i for i, q in enumerate(questions) if q.get("question_no") == child.get("question_no")), None)
                if child_index is not None:
                    surviving[child_index] = True
            continue
        if parent_marks is not None and all(mark is None for mark in child_marks):
            surviving[parent_index] = True
            for child in children:
                child_index = next((i for i, q in enumerate(questions) if q.get("question_no") == child.get("question_no")), None)
                if child_index is not None:
                    surviving[child_index] = False
            continue
        if parent_marks is not None and any(has_marks(mark) for mark in child_marks):
            surviving[parent_index] = False
            for child in children:
                child_index = next((i for i, q in enumerate(questions) if q.get("question_no") == child.get("question_no")), None)
                if child_index is not None:
                    surviving[child_index] = True
            continue

    for idx, question in enumerate(questions):
        if surviving[idx] or idx not in {i for i, q in enumerate(questions) if q.get("question_no") in {question.get("question_no") for question in questions}}:
            order.append(question)

    # Re-run the decision against the surviving set to preserve the original
    # ordering while filtering out duplicate hierarchy members.
    filtered = []
    for idx, question in enumerate(questions):
        if surviving[idx]:
            filtered.append(question)
    return filtered


def parse_qp_ai(extracted_data: dict, validated_cos: list[dict] | None = None) -> dict:
    """LLM-based Question Paper parser.

    Deliberately does not attempt CO inference for untagged questions -
    the model is explicitly instructed to leave co_ids empty rather than
    guess, matching the confirmed design: missing CO tags are filled in by
    faculty via a manual tick-table, never by an LLM guess.
    """
    raw_text = extracted_data.get("raw_text", "")

    result = generate_json(
        prompt=build_qp_prompt(raw_text, validated_cos=validated_cos),
        schema=QP_SCHEMA
    )

    validated = QPResponse.model_validate(
        {"questions": result.get("questions", [])}
    )

    questions = [q.model_dump() for q in validated.questions]
    for q in questions:
        q["co_ids"] = [_normalize_co_id(c) for c in q.get("co_ids", [])]

    return {
        "questions": questions
    }