import json


def build_co_prompt(raw_text: str) -> str:
    """Builds the prompt for extracting Course Outcomes only."""

    schema = {
        "course_outcomes": [
            {
                "id": "",
                "description": ""
            }
        ]
    }

    return f"""
You are an AI system that extracts structured Course Outcomes from academic Course Policy documents.

Your task is to extract ONLY Course Outcomes (COs).

Field definitions:
- id: the CO identifier, such as CO1, CO2, CO3, etc.
- description: the full CO text.

Rules:
1. Extract only Course Outcomes. Do not extract Course Objectives, assessment details, references, teaching methodology, tutorial plans, or any other sections.
2. Use semantic understanding of the document. Do not rely on text patterns or formatting assumptions.
3. If the document contains no Course Outcomes, return an empty array for course_outcomes.
4. Do not include markdown, comments, explanations, or summaries.
5. Return exactly one JSON object.

==================== DOCUMENT ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY this JSON structure:

{json.dumps(schema, indent=2)}
"""