import json


def build_metadata_prompt(raw_text: str) -> str:
    """
    Builds the prompt for extracting ONLY course metadata.
    """

    schema = {
        "metadata": {
            "course_name": "",
            "course_abbreviation": "",
            "course_code": "",
            "department": "",
            "program": "",
            "semester": "",
            "credits": "",
            "academic_year": "",
            "regulation": ""
        }
    }

    return f"""
You are an AI system that extracts structured information from academic Course Policy documents.

Your task is to extract ONLY the course metadata.

Field Definitions:

- course_name:
  The complete official name of the course.

- course_abbreviation:
  The short name, acronym, or abbreviated form of the course if explicitly present.
  If no abbreviation exists, return an empty string.

- course_code:
  The official alphanumeric identifier assigned to the course.
  Return ONLY the identifier.
  Do NOT include abbreviations, brackets, labels, punctuation or surrounding text.

- department:
  The academic department offering the course.

- program:
  The degree programme(s) for which this course is offered.

- semester:
  The semester in which this course is offered.

- credits:
  Total course credits.

- academic_year:
  Academic year of the course policy.

- regulation:
  Regulation / curriculum version if explicitly mentioned.

Rules:

1. Extract only information explicitly present.
2. Never guess missing values.
3. If a field is unavailable, return an empty string.
4. Do not summarize.
5. Do not explain.
6. Do not return markdown.
7. Return exactly one JSON object.

==================== DOCUMENT ====================

{raw_text}

================== END DOCUMENT ==================

Return ONLY this JSON structure:

{json.dumps(schema, indent=2)}
"""