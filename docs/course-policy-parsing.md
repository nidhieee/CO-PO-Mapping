# Course Policy Parsing

This module governs the extraction and storage of academic metadata (COs, POs, PSOs, and their mappings) from uploaded Course Policy documents.

## Design & Architecture

The pipeline begins in `backend/routes/course_policies.py`. When a user uploads a PDF, the system extracts the text using `PyMuPDF` (`pdfplumber` is an alternative available in the stack). The raw text is passed to an AI parser in `backend/modules/cp/cp_parser_ai.py`, which communicates with a local Ollama instance via `llm_client.py`.

The AI is prompted to return a strictly formatted JSON object containing arrays for `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, and an object for `co_po_mapping`. The output is validated via `backend/schemas/course_policy.py` before being committed to the database.

See [docs/ai-integration.md § The LLM Client](ai-integration.md) for details on the Ollama connection.

## Corrections & Bug Fixes

- **CO-PO Mapping Strength Type Crash**: The LLM output and report generator consistently use string-based letter notations (`"H"`, `"M"`, `"L"`) for mapping strengths. However, `backend/services/course_policy_service.py` currently attempts an unsafe `int(strength)` cast before saving to the `COPOMapping` table (which expects an Integer). This is a known crash vector that requires an explicit mapping layer (e.g., `{"H": 3, "M": 2, "L": 1}`).

## Open Questions / Deferred

- **Document Persistence Layer**: The system currently accepts uploads of any size without limitations, loading the entire file into memory before processing. We need to define upper bounds for file sizes and potentially stream the uploads to persistent object storage.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Initial CP Parsing pipeline defined with `cp_parser_ai.py`. |
| 2026-09-05 | Identified critical data-type mismatch crash in `COPOMapping` persistence logic. |
