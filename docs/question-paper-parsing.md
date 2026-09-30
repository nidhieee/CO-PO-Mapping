# Question Paper Parsing

This module processes uploaded Question Papers to extract individual questions, maximum marks, and their mapped Course Outcomes (COs).

## Design & Architecture

Located primarily in `backend/modules/qp/`, the extraction follows a similar AI-driven pipeline to the Course Policy parser. Uploaded PDFs are converted to text and passed to Ollama, prompting for a JSON array of questions, each with an ID, description, max marks, and an array of mapped CO tags.

The system handles many-to-many relationships gracefully: a single question can map to multiple COs. This is stored in the database via the `QuestionCOMapping` join table (`backend/models/assessment.py`), rather than a flat column on the `Question` model. This structure was chosen intentionally to allow for future enhancements, such as varying weights for different COs within the same question.

## Corrections & Bug Fixes

- **Parent-Child Question Hierarchy**: The database schema explicitly includes a `parent_question_id` to handle nested questions (e.g., Q1a, Q1b). However, the current AI extraction logic does not reliably detect or output hierarchical structures. The `question_service.py` explicitly leaves this field as `None` for all extracted questions. Support for nested questions is currently inactive.

## Open Questions / Deferred

- **Transaction Integrity**: The persistence loop in `question_service.py` flushes each question individually. A database error halfway through an assessment's questions could leave the session in a dirty state, leading to partial extraction saves. Transaction boundaries need to be hardened.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | AI extraction pipeline built for Question Papers. |
| 2026-09-05 | Documented the intentionally deactivated hierarchical question support. |
