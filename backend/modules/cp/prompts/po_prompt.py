import json
import re


def extract_po_pso_candidates(raw_text: str) -> dict:
    """Deterministically extracts POs/PSOs from a numbered definition list
    like '1. PO-1 An ability to apply knowledge of mathematics...' using
    regex, instead of relying on an LLM to search the whole document and
    distinguish POs from COs/topics itself.

    This mirrors the fix applied to CO-PO mapping extraction: testing showed
    that even with an explicit rule describing this exact pattern (a
    numbered PO list appearing under a differently-titled heading like
    'CO-PO Mapping'), a 7B local model reliably returned an empty array
    instead of taking the risk of extracting it - the combined task of
    searching + distinguishing + parsing was too much. Regex extraction
    removes that burden entirely for documents formatted this way.

    Returns {"program_outcomes": [...], "program_specific_outcomes": [...]}.
    Each list is only populated if the matches found look like a real,
    confident list (numbers form a contiguous run starting at 1) - a single
    stray match elsewhere in the document should not be treated as a real
    PO/PSO list. If a list isn't confident, the caller should fall back to
    the LLM-based prompt instead of using an empty/partial regex result.
    """
    pattern = re.compile(r"(?m)^\s*\d+\.\s*(PSO|PO)\s*-?\s*(\d+)\s+")

    def _collect(kind: str) -> list:
        matches = [m for m in pattern.finditer(raw_text) if m.group(1).upper() == kind]
        items = []
        for i, m in enumerate(matches):
            label = f"{kind}{m.group(2)}"
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else min(
                start + 500, len(raw_text)
            )
            desc = raw_text[start:end].strip()
            desc = re.sub(r"\s+", " ", desc)

            # Trim anything that leaked in past the real list item - the
            # next numbered PO/PSO entry, the strength legend line, or (for
            # whichever item happens to fall last on a page) the document's
            # own repeating page header/footer text. Cut at whichever of
            # these appears earliest, not just the first one checked -
            # otherwise a later marker can leak through if an earlier
            # pattern isn't present in this particular description.
            cutoff_patterns = [
                r"\b\d+\.\s*(?:PSO|PO)\s*-?\s*\d+\b",
                r"\bM\s*-?\s*Medium mapping\b",
                r"\bCourse Policy\s*:",
            ]
            earliest = len(desc)
            for pat in cutoff_patterns:
                m = re.search(pat, desc, flags=re.IGNORECASE)
                if m and m.start() < earliest:
                    earliest = m.start()
            desc = desc[:earliest].strip()
            items.append({"id": label, "description": desc})
        return items

    def _is_confident(items: list) -> bool:
        if len(items) < 3:
            return False
        nums = sorted(int(re.sub(r"\D", "", it["id"])) for it in items)
        return nums == list(range(1, len(nums) + 1))

    pos = _collect("PO")
    psos = _collect("PSO")

    return {
        "program_outcomes": pos if _is_confident(pos) else [],
        "program_specific_outcomes": psos if _is_confident(psos) else [],
        "po_confident": _is_confident(pos),
        "pso_confident": _is_confident(psos),
    }


def build_po_prompt(raw_text: str) -> str:
    """Builds the prompt for extracting POs and PSOs."""

    schema = {
        "program_outcomes": [
            {
                "id": "",
                "description": ""
            }
        ],
        "program_specific_outcomes": [
            {
                "id": "",
                "description": ""
            }
        ]
    }

    return f"""
You are an AI system that extracts structured outcome definitions from academic Course Policy documents.

Your task is to extract ONLY Program Outcomes (POs) and Program Specific Outcomes (PSOs).

Field definitions:
- program_outcomes: an array of PO objects.
- program_specific_outcomes: an array of PSO objects.
- id: the PO or PSO identifier, such as PO1, PO2, PSO1, PSO2, etc.
- description: the full description text.

Rules:
1. Extract only POs and PSOs. Do NOT extract Course Objectives or Course Outcomes (CO1, CO2, etc.) under any circumstances, even if you cannot find POs/PSOs elsewhere in the document.
2. A valid PO id always starts with "PO" (e.g. PO1, PO 1, PO-1 — these are all the same identifier, just formatted differently by different documents; normalize to "PO1" style in your output). A valid PSO id always starts with "PSO" the same way. If you find yourself about to output an id starting with "CO", stop — that is a Course Outcome, not a Program Outcome, and must be excluded.
3. Program Outcomes are typically a fixed, generic list (e.g. 10-12 items describing engineering-graduate attributes such as problem analysis, design, ethics, teamwork, communication) and are usually NOT specific to this one course's syllabus content. If the text you are reading closely mirrors the course's own topic list, you are likely in the wrong section — keep looking elsewhere in the document.
4. POs are not always under a heading literally titled "Program Outcomes" — they are sometimes listed as a numbered definition list (e.g. "1. PO-1 An ability to apply knowledge of mathematics...") inside a section titled something else entirely, such as "CO-PO Mapping" or "Course Outcomes and mapping with Program Outcomes", usually appearing just before the actual mapping matrix/table. Look for this pattern (a numbered list of generic engineering-graduate ability statements) regardless of what the enclosing heading is called.
5. PSOs must come from an explicit, dedicated list of PSO definitions (e.g. "PSO1: ...", "PSO-1: ..." each as its own item). Do NOT construct a PSO description by repurposing text from unrelated sections such as the Course Objectives, Course Introduction, or Importance of the Course — even if that text seems topically related. If the document only shows "PSO1"/"PSO2" as bare column headers in a mapping table with no accompanying definition text anywhere else in the document, return an empty array for program_specific_outcomes. An empty result is correct and expected in that case; inventing a description is a serious error.
6. Use semantic understanding rather than formatting assumptions.
7. If no POs are found, return an empty array for program_outcomes. Do NOT return a placeholder entry with empty id/description — omit it entirely instead.
8. Do not include markdown, explanations, or summaries.
9. Return exactly one JSON object.

==================== DOCUMENT ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY this JSON structure:

{json.dumps(schema, indent=2)}
"""