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

The current extraction logic (`cp_extractor.py`, `pdf_utils.py`) swallows every error. There is no OCR, by decision (DEC-75: PDF only, no OCR or DOCX). Encrypted, corrupt, or scanned PDFs produce an empty text string, but the pipeline still calls the LLM with this empty text, risking LLM hallucinations (B-24).

### 2.3 Extraction Pipeline Architecture

Extraction runs as a background job in the worker process, not in the upload request (T1.3, DEC-40; the whole flow is in [setup-and-architecture.md §2.9](setup-and-architecture.md)). The upload route checks the request, stores the PDF in the temp folder and queues a job; the worker (`backend/worker/runner.py`) then:

1. reads the file and calls `extract_course_policy` / `extract_questions` (`services/course_policy_service.py`, `services/question_service.py`), which check Ollama once more and run the unchanged pipelines `process_cp` / `process_qp` — with no database session open;
2. saves the result with `persist_course_policy` / `persist_questions` in one transaction.

So an extraction no longer stalls the API (B-16), and only one runs at a time: there is a single worker and it takes one job at a time.

**Steps.** The pipelines report which step they are on through an optional `progress` callback (default `None`, added in T1.3 without changing any extraction logic); the worker writes it to the job, and the UI lists the steps:

| Kind | Steps | Where the step starts |
|---|---|---|
| Course Policy | Reading PDF → Course details → Course outcomes → Program outcomes → CO-PO mapping → Assessment scheme → Saving | `process_cp` (PDF text and tables), then one step per call in `parse_cp_ai` (metadata, COs, POs/PSOs — regex first, LLM only if needed —, mapping, scheme); "Saving" is the worker's database transaction |
| Question Paper | Reading PDF → Questions → CO tags → Saving | `process_qp` (PDF text), the one LLM call in `parse_qp_ai`, then normalising and validating the CO tags; "Saving" is the worker's database transaction |

**CO × assessment table (M2.4, DEC-108):** inside the "Assessment scheme" step (no extra step, no LLM call, no extra time) `modules/cp/assessment_co_map.read_assessment_co_table` looks through the pdfplumber tables `extract_cp` already returned for the course policy's "Assessments and Mapping to Course Outcomes" table: the first CO × component tick grid, either way round (COs as rows and components as columns, as the DM course policy prints it on page 9, or components as rows), ticks written Y, Yes, ✓, ✔, √, X, * or 1; a CO × PO / PSO grid is never taken for it. Each component name is matched to a card of the scheme (`build_assessment_components`: a "Class Test" row of two tests makes "Class Test 1" and "Class Test 2") or, failing that, to a scheme row with no card (TEE, totals), by a normalized name (case, punctuation and spacing ignored, "CT-1" = "CT1" = "Class Test 1", plurals folded, a name whose words are all in the other with the same numbers matches); unmatched names are kept with `scheme_index` null. Stored as `course_policies.assessment_co_map` (JSONB, migration `b7e4c2a9d361`): `[{component (as written), scheme_index, card, co_codes, provenance: {method: "table", page}}]`, NULL when there is no table. Test CPs: the DM course policy has it (7 × 7: CO-1 … CO-5 × Class Test 1, Class Test 2, Tutorials, Class Participation, Presentation, TEE, "Y"); the SQA course policy and the DM syllabus have none.

**Set A / B papers (M2.5, DEC-110):** `modules/qp/qp_sets.py`, no LLM. A set marker is a short line of its own saying "Set A", "SET-B", "Set: A", "Set No. C", "(Set D)", "Paper Set A" or "Question Paper Set - B" (letters A–H; at most a few short words after it, never "=" or "{", so "Let Set A = {1, 2}" in a question is not one). `detect_label(text, filename)`: the first marker in the text, else the file name's suffix ("CT1_A.pdf", "MT-B.pdf", "paper SetA.pdf", "qp_set_b.pdf"), else none. `split_sets(text)`: a PDF with two or more different labels is cut at the marker lines (a repeated marker of the same set, e.g. a page header, does not start a new one; the header text before the first marker goes with the first set) and `process_qp` extracts each piece on its own; the progress steps are reported for the first set only, so `QP_STEPS` is unchanged. Set A is the primary when there is one, else the first set. No marker and no file-name suffix: one paper, `qp_sets` stays NULL; "Add another set" then names the paper A and the new one the next free letter.

The backend starts without Ollama and never launches it (T0.2a, fixes B-19). Ollama is checked when a file is uploaded (503, nothing queued) and again by the worker right before it extracts (the job fails with the same message).

### 2.4 Error Handling & Retries

The `requests.post` call to Ollama currently lacks exponential backoff or retry logic. If the local GPU is saturated, the request fails permanently.

Raw LLM responses and Ollama error bodies are printed to stdout, meaning document text (and potentially PII if not careful) ends up in system logs (S-07).

**Database errors are not extraction errors (T1.2, NEW-09; job errors since T1.3):** a failed job carries a user-safe `error`, never a stack trace or a raw database / LLM message. A SQLAlchemy `OperationalError` / `DBAPIError` while the worker extracts or saves → "Database unavailable, please try again"; a typed service error (e.g. Ollama not running, the assessment was deleted meanwhile) → its own message; anything else → "Course Policy extraction failed. Please check the document and try again." (or "Question Paper …"). In every case the save transaction is rolled back. While queueing, the upload route still answers 503 `DatabaseUnavailableError` for a database error and 503 `LLMUnavailableError` when Ollama is down.

### 2.5 Marks Sheet Parsing

Marks files (.xlsx) are parsed without LLMs using pandas and openpyxl (`marks_extractor.py`, `marks_parser.py`, `marks_normalizer.py`, `marks_validator.py`).
- **Sub-part header detection (B-01):** A row is only classified as a sub-part header if its student identifier column is empty AND at least half of the question columns contain sub-part labels (`a–h`, `i–v`). Students named "A" or single-letter "Div" columns (e.g. A, B) are preserved and never mistaken for headers.
- **Empty & Max Marks row handling (B-02):** Rows without student IDs and without marks are skipped and reported in the response warnings (`Row X skipped: no student ID`). Rows matching `/max/i` in their first cell are recognized as "Max Marks" rows: excluded from student data, compared against question `max_marks` from the assessment's question paper, and flagged with warnings on mismatch. Rows that have marks but no student ID are rejected.
- **Question ID Normalization (B-05):** Standardized across QP, marks, and attainment calculation via a single shared `normalize_question_id`. Canonical format strips "Q", "Q.", spaces, dots, and normalizes casing (e.g. `1(a)`, `Q.1(a)`, `q1 (a)`, `1a` match; numeric headers like `1` or `2(a)` are recognized).
- **Mark Range Validation (B-09):** Every student mark is verified to satisfy `0 <= mark <= question.max_marks`. Any out-of-range mark is collected and rejected with exact Excel cell coordinates (e.g. `D12: 99 is above max 10 for Q2(a)`).
- **Blank Names (B-10):** Blank student names are sanitized to empty strings (`""`) and never stored as literal `"nan"`.

### 2.6 Provenance of extracted values (T1.2)

Every saved CO, PO, PSO, CO-PO mapping cell and question keeps a `provenance` record (see database.md §2.2) saying which step produced it:

| Row | `method` | `page` | `source_text` | `original_value` |
|---|---|---|---|---|
| Mapping cell read from the CO-PO table | `table` | the table's page | e.g. `CO1: PO6 = H` | the cell as written (`"H"`), before it became 1/2/3 |
| Mapping cell the table step did not find | `llm` | null | null | the strength the LLM returned |
| PO / PSO from the numbered-list regex | `regex` | null | the id and description as matched | `{id, description}` |
| CO, and any PO / PSO from the LLM fallback | `llm` | null | null | `{id, description}` |
| Question | `llm` | null | null | `{question_no, text, marks, co_ids}` |

`manual` marks rows a teacher added or edited through the review API (T2.1): an edit sets `method` to `manual`, adds `edited_by` / `edited_at` and keeps `original_value` (the value as first extracted, never overwritten), `page` and `source_text`; a row added by hand starts as `manual` with `original_value` null. Extraction itself is unchanged. Provenance is stored only: no endpoint returns it.

The extraction modules (`modules/cp`, `modules/qp`) return the parsed values but not which step produced each one, so `backend/services/provenance.py` works the method out at save time by running the same deterministic helpers on the same file: `extract_cp` (text and tables), `extract_po_pso_candidates` (the PO regex and its confidence) and `find_co_po_tables` / `extract_matrix_pairs` (the table reader). This reads the PDF a second time (no LLM call) and never fails an upload: if it cannot work the method out, rows are recorded as `llm`. Passing page and source text per field out of the extraction itself is on Manav's backlog.

### 2.7 Upload hardening and input verification (T5.1, DEC-78)

Before documents are queued for LLM extraction or ingested into the marks pipeline, `backend/services/upload_security.py` enforces rigorous input validation:

- **File signatures (415):** CP and QP documents must start with `%PDF-` magic bytes ("Only PDF files are accepted."). Marks files must be valid zip archives containing `xl/workbook.xml` ("Only .xlsx files are accepted."). Files disguised with swapped extensions are rejected before any disk write or LLM invocation.
- **Size and zip-bomb caps (413):** Compressed upload size is capped at 20 MB (`MAX_UPLOAD_MB=20`). `.xlsx` files are inspected in memory to ensure uncompressed contents do not exceed 50 MB (`MAX_XLSX_UNCOMPRESSED_MB=50`), no individual entry exceeds a 100:1 compression ratio, and total zip entries do not exceed 1000. PDFs are verified to not exceed 30 pages (`MAX_PDF_PAGES=30`), counted cheaply without full text extraction or rendering.
- **Time limits:** Background extraction jobs running longer than 30 minutes (`JOB_TIMEOUT_MINUTES=30`) are failed during heartbeat checks with "Extraction took too long. Try again or enter it manually.". Request-time marks spreadsheet parsing is bounded by a 60-second execution timeout (`MARKS_PARSE_TIMEOUT_SECONDS=60`), returning 422 on timeout.
- **Filename sanitization:** User-provided filenames have path components, null bytes, and ASCII control characters stripped and are truncated to 200 characters for display only. Disk operations in `tmp_jobs/` strictly use UUID-derived filenames (`<job_id>.pdf`).
- **User-level rate limiting (429):** Uploads are limited to 10 per minute per user ID (`UPLOADS_PER_MINUTE=10`), and each user is limited to at most 3 active (queued or running) extraction jobs (`MAX_ACTIVE_JOBS_PER_USER=3`).

## 3. Known issues

- **B-16** — Upload routes block the event loop. → fixed for CP and QP by [PLAN.md T1.3](PLAN.md) (DONE 2026-10-12)
- **B-19** — The API refuses to start unless Ollama is running. → fixed by [PLAN.md T0.2a](PLAN.md) (DONE 2026-10-12)
- **B-24** — Scanned/encrypted PDFs silently produce empty text; the LLM is still called. T2.6 will refuse them with "This PDF has no readable text. Enter it manually." (no OCR, DEC-75). → [PLAN.md T2.6](PLAN.md)
- **B-25** — Duplicate CO or PO codes from the LLM cause an unhandled 502. → [PLAN.md T2.6](PLAN.md)
- **B-28** — `llm_client.py` is duplicated between `cp/` and `qp/`. → [PLAN.md T0.11](PLAN.md)
- **S-04** — No rate limits or concurrency caps on LLM work. → fixed by [PLAN.md T5.1](PLAN.md) (DONE 2026-10-15)
- **S-05** — File checks look only at extension; zip bombs and unbounded PDFs. → fixed by [PLAN.md T5.1](PLAN.md) (DONE 2026-10-15)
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
| 2026-10-12 | T1.2: provenance (`table` / `regex` / `llm`) recorded on every extracted row at save time (`services/provenance.py`); database errors during CP/QP upload return 503 "Database unavailable, please try again" instead of the extraction-failed message (NEW-09). Extraction modules unchanged. | PLAN.md T1.2 |
| 2026-10-12 | T1.3 (DEC-40): CP and QP extraction moved out of the upload request into a background job run by the worker (`backend/worker/`), one at a time, with no DB session held during LLM calls. `process_cp`, `parse_cp_ai`, `process_qp` and `parse_qp_ai` gained an optional `progress` callback that names each step; extraction logic unchanged. Failures become a failed job with a user-safe error. | PLAN.md T1.3 |
| 2026-10-14 | T2.1: review edits record provenance `manual` (with `edited_by` / `edited_at`) and keep the extracted `original_value`; the extraction modules are unchanged. | PLAN.md T2.1 |
| 2026-10-15 | T5.1 (DEC-78): upload hardening (fixes S-04, S-05). Signatures (%PDF-, xl/workbook.xml -> 415), size caps (20 MB upload, 50 MB uncompressed xlsx, 100:1 ratio, 1000 entries, 30 PDF pages -> 413), timeouts (30-min job timeout fails with user message, 60-s marks parse timeout -> 422), sanitized filenames (UUID on disk), per-user rate limits (10 uploads/min, 3 active jobs -> 429). | PLAN.md T5.1 |
| 2026-10-22 | M2.4 (DEC-108): the course policy's "Assessments and Mapping to Course Outcomes" table read deterministically from the extracted tables in the Assessment scheme step (`modules/cp/assessment_co_map.py`), stored as `course_policies.assessment_co_map` (migration `b7e4c2a9d361`); `CP_STEPS` unchanged. |
| 2026-10-22 | M2.5 (DEC-110): Set A / B detection and splitting in `modules/qp/qp_sets.py` (text markers, file name suffix); `process_qp` extracts each set of a multi-set PDF, `QP_STEPS` unchanged; "Add another set" is a qp_extract job with `jobs.mode = "add_set"` (migration `c3f8a1d6e924`). |
