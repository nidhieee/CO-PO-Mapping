import json


def build_assessment_prompt(raw_text: str) -> str:
    """
    Builds the prompt for extracting the Assessment Scheme.
    """

    schema = {
        "assessment_scheme": [
            {
                "assessment_type": "",
                "weightage": "",
                "rules": ""
            }
        ]
    }

    return f"""
You are an AI system that extracts structured Assessment Schemes from academic Course Policy documents.

Your task is to extract ONLY the Assessment Scheme.

Field Definitions:

- assessment_type:
  The name/type of the assessment (e.g., Internal, Mid-term, End-term, Assignment, Quiz, etc.).
  Do NOT guess. If not explicitly present, use an empty string.

- weightage:
  The weightage, percentage, or marks allocated for this assessment (e.g., "20%", "50 marks", "10 points").
  If not explicitly present, use an empty string.

- rules:
  Any explicitly stated rules, conditions, or guidelines associated with this assessment (e.g., "Best of 2", "linked to 75% attendance", "No makeup exam").
  If not explicitly present, use an empty string.

Rules:

1. Extract only information explicitly present.
2. Never guess missing values.
3. If a field is unavailable, return an empty string.
4. If the document contains no Assessment Scheme, return an empty array for assessment_scheme.
5. Do not summarize.
6. Do not explain.
7. Do not return markdown.
8. Return exactly one JSON object.

==================== DOCUMENT ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY this JSON structure:

{json.dumps(schema, indent=2)}
"""
