# AI and Parsing

## 1. Purpose

This module details how the system interfaces with large language models to extract structured data from unstructured academic documents (Course Policies and Question Papers).

## 2. How it works now

### 2.1 The LLM Client

The backend utilizes `qwen2.5:7b` running locally via Ollama to perform NLP extraction (DEC-04). The interaction is handled by client files `backend/modules/cp/llm_client.py` and `backend/modules/qp/llm_client.py`.

The system defines specialized Pydantic schema validation structures, converts them into strict JSON prompts, and sends them to the Ollama API endpoint (`http://localhost:11434/api/generate`).

The two `llm_client.py` files are perfectly duplicated today. They read the exact same environment variables and implement identical logic. (B-28, T0.11 plans to merge them).

### 2.2 Text Extraction from PDF

Before reaching the LLM, PDFs are parsed into raw text using PyMuPDF (`fitz`) and `pdfplumber` (for tables).

The current extraction logic (`cp_extractor.py`, `pdf_utils.py`) swallows every error and lacks OCR capabilities. Encrypted, corrupt, or scanned PDFs produce an empty text string, but the pipeline still calls the LLM with this empty text, risking LLM hallucinations (B-24).

### 2.3 Extraction Pipeline Architecture

The upload routes (`course_policies.py`, `questions.py`) are defined as `async def`, but they call the blocking LLM functions synchronously without yielding to the event loop. Consequently, every extraction stalls the entire FastAPI server for all users until it finishes (B-16).

If `DATABASE_URL` is configured but Ollama is not running on port 11434 at startup, `main.py` explicitly tries to start it via `subprocess`. If that fails, it crashes the server completely. (B-19).

### 2.4 Error Handling & Retries

The `requests.post` call to Ollama currently lacks exponential backoff or retry logic. If the local GPU is saturated, the request fails permanently.

Raw LLM responses and Ollama error bodies are printed to stdout, meaning document text (and potentially PII if not careful) ends up in system logs (S-07).

### 2.5 Marks Sheet Parsing

Marks files (.xlsx) are parsed without LLMs using pandas and openpyxl (`marks_extractor.py`, `marks_parser.py`, `marks_normalizer.py`, `marks_validator.py`).
- **Sub-part header detection (B-01):** A row is only classified as a sub-part header if its student identifier column is empty AND at least half of the question columns contain sub-part labels (`a–h`, `i–v`). Students named "A" or single-letter "Div" columns (e.g. A, B) are preserved and never mistaken for headers.
- **Empty & Max Marks row handling (B-02):** Rows without student IDs and without marks are skipped and reported in the response warnings (`Row X skipped: no student ID`). Rows matching `/max/i` in their first cell are recognized as "Max Marks" rows: excluded from student data, compared against question `max_marks` from the assessment's question paper, and flagged with warnings on mismatch. Rows that have marks but no student ID are rejected.
- **Question ID Normalization (B-05):** Standardized across QP, marks, and attainment calculation via a single shared `normalize_question_id`. Canonical format strips "Q", "Q.", spaces, dots, and normalizes casing (e.g. `1(a)`, `Q.1(a)`, `q1 (a)`, `1a` match; numeric headers like `1` or `2(a)` are recognized).
- **Mark Range Validation (B-09):** Every student mark is verified to satisfy `0 <= mark <= question.max_marks`. Any out-of-range mark is collected and rejected with exact Excel cell coordinates (e.g. `D12: 99 is above max 10 for Q2(a)`).
- **Blank Names (B-10):** Blank student names are sanitized to empty strings (`""`) and never stored as literal `"nan"`.

## 3. Known issues

- **B-16** — Upload routes block the event loop. → [PLAN.md T0.2](PLAN.md)
- **B-19** — The API refuses to start unless Ollama is running. → [PLAN.md T0.2](PLAN.md)
- **B-24** — Scanned/encrypted PDFs silently produce empty text; the LLM is still called. → [PLAN.md T2.6](PLAN.md)
- **B-25** — Duplicate CO or PO codes from the LLM cause an unhandled 502. → [PLAN.md T2.6](PLAN.md)
- **B-28** — `llm_client.py` is duplicated between `cp/` and `qp/`. → [PLAN.md T0.11](PLAN.md)
- **S-07** — Raw LLM responses and errors are printed to stdout. → [PLAN.md T5.4](PLAN.md)
- **NEW-06** — CP extraction takes ~7.5 min on a 4 GB GPU (5 LLM calls). → [PLAN.md QF-4](PLAN.md)
- **NEW-07** — PO regex misses "2.2.1 PO-1:" numbering, falling through to a 3-minute LLM call. → [PLAN.md QF-4](PLAN.md)
- Missing retry logic on Ollama requests.

## 4. Open questions

- [D-13](shared_decisions.md) — Is local-only Ollama required, or may CP/QP text go to a hosted model? What GPU will the deployed system have?

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Introduced Ollama integration for CP and QP extraction. | ai-integration.md |
| 2026-09-05 | Identified duplicate client logic, lack of transient failure retries, and startup crash behavior. | ai-integration.md |
| 2026-09-30 | Full audit identified blocking event loop (B-16), logged documents (S-07), fabrication risk on empty PDFs (B-24). | Audit of 2026-09-30 (§6, §13) |
| 2026-10-10 | Smoke test logged extraction speed (NEW-06) and regex flaws (NEW-07). Conflict-markers in `qp/llm_client.py` resolved. | PLAN.md H-1, H-2 |
| 2026-10-11 | T0.5 (fixes B-01, B-02, B-05, B-06, B-09, B-10): Robust marks parsing heuristics, sub-part header detection requiring empty ID + >=50% labels, Max Marks row detection & validation, skipped ID-less rows reporting, cell-referenced out-of-range mark rejection, shared `normalize_question_id`, and nan name cleanup. | PLAN.md T0.5 |
