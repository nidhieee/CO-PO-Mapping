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

### 2.3a QP extraction: LLM, then deterministic rules (M3.2 / M3.3, DEC-111)

- **Prompt** (`modules/qp/qp_parser_ai.build_qp_prompt`): only the scorable items (each item carrying its own marks) are asked for, with `question_no` exactly as printed in the "Q1(a)(i)" form, marks, co_ids, choice_group and text. **Headings come from the deterministic post-pass only** (M3.2 follow-up): asking the model for every heading added output tokens and pushed a paper past the old 300 s timeout (~5 output tokens/s on a laptop). The example has no CO (`"co_ids": []`), so an untagged question is not defaulted to CO1. Output kept compact (no BL or k asked of the model: time = output tokens).
- **Post-pass** (`modules/qp/qp_text_rules.py`, pure, applied by `process_qp` to every set): `find_items` walks the paper's numbering from the first "Q<n>" line ("Q1.)", "Q4.) <stem>", "a.)" / "a)", "i)" / "ii)" — a roman numeral is a sub-part when a part is open and it is not that part's next letter), so the instructions are never items; `parse_tag_line` reads each item's trailing tag ("CO-1,BL-1,3[0.5]": CO1, BL [1, 3], 0.5 marks). Merged with the LLM's list: a leaf the LLM missed is added from the text (provenance method `regex`); marks or COs disagreeing with a clear tag line take the tag line's value (the LLM's kept in provenance `original_value`); a heading the LLM skipped is added with marks null, one it gave marks to becomes a heading again; `bloom_levels` come from the tag lines. A text without "Q<n>" numbering is left as the LLM returned it.
- **Choice rule** (`parse_choice_rule`): "The first question is compulsory. Attempt any two questions from the remaining questions", "Attempt any 3 out of 5", "Answer any two of Q2–Q5" (k as a word two … ten or a digit) → the compulsory top-level questions and one group {members, choose}; set on every question (`is_compulsory`, `choice_group` "Any 2 of Q2–Q4", `choose_count`) and returned as `parsed_data["choice_rule"]`. No rule found → None (nothing guessed).
- **Record fields:** `QuestionRecord` has `bloom_levels: list[int]` and `choose_count`, both filled by the post-pass; old answers without them still validate.
- **Validator:** a heading (another item numbered under it) without marks or CO is not reported as missing marks / CO.
- **Replay** (M3.1 recordings, unchanged LLM answers): MTT1_25_A 79.1% → **100%**, MTT1_25_B 71.7% → **100%** — all from the post-pass; the prompt change needs a new recording (bench `--record`).

### 2.3b Measuring QP extraction: the bench and the baseline (M3.1)

- **Bench** (from `backend/`, needs Ollama, ~5 min a paper): `python -m scripts.bench_qp <pdf> --expected <expected.json> [--record] [--out report.md]`. Checks Ollama (`llm_health`) and prints the model, runs the real pipeline (`process_qp`, then the save-time structuring of `question_service._save_extracted_questions` on an in-memory stand-in session — the database is never touched) and prints: time per step and per LLM call (prompt tokens = Ollama's `prompt_eval_count`, output tokens = `eval_count`, seconds = `total_duration`) and the total; accuracy against the expected file; a last line `time Xs · score Y% · leaves a/b`. Exit 0 always.
- **Measuring hook:** `modules/qp/llm_client.collect_metrics()` (off by default; only the bench turns it on) records per call the step (set by the bench's progress callback), Ollama's counts and time, and the raw answer in memory. Requests, parsing and logging are unchanged (the answer is never logged). `parse_content` is the same JSON parsing `generate_json` always did, shared with the replay.
- **Expected files:** `backend/tests/fixtures/qp/<paper>.expected.json` — `{paper, total_marks, course_outcomes, baseline_score, needs_check, questions: [{question_no as printed "Q1(a)(i)", parent, marks (null for a heading), co_codes, bloom_level, compulsory}], groups: [{members, choose}]}`, drafted from the PDF text of `test_qp/MTT1_25_A.pdf` / `MTT1_25_B.pdf` (18 rows each: 6 headings, 12 leaves, total 10). `needs_check` lists what a person must confirm against the PDF (e.g. several BL levels printed on one question: the highest is stored).
- **Scoring** (`modules/qp/qp_scoring.py`, shared by the bench and the test): questions matched by normalized number; categories leaves (P0-3), parents returned by the LLM itself (P0-1), parent links, numbering written "Q1(a)(i)" (P0-4), marks, CO set (P0-2), compulsory, Bloom's level (P0-6), optional groups and k (P0-5); overall % = all items right / all items. Today's schema (`QuestionRecord`) has no `bloom_level` or `choose_count`, so BL and k score 0 until M3.3.
- **Recording and replay:** `--record` saves the PDF text and every raw LLM answer to `backend/tests/fixtures/qp/<paper>.recorded.json` and fills `baseline_score` when still null. `tests/test_m31_qp_baseline.py` replays the answers in order through the same pipeline (no Ollama, no PDF), asserts the score stays >= `baseline_score`, and has one `xfail(strict=True)` test per P0 item (a fix makes it XPASS and fails until the xfail is removed). Without a recording the paper's tests are skipped with the command. **Re-record** after a prompt or model change: run the bench with `--record` again, then set `baseline_score` to the new score if it is meant to be the new floor.

### 2.3c CP evaluation scheme: read from the table by code (M3.4, P0-7, NEW-18, DEC-113)

The "Assessment scheme" step of `parse_cp_ai` first reads the evaluation-scheme table from the pdfplumber tables `extract_cp` already returns (`modules/cp/scheme_table.read_scheme_table`, pure, no LLM); `generate_json` with the assessment prompt runs only when no table is found (as before). `parsed_data.assessment_scheme_source` says which: `{"source": "table", "page": 8}` or `{"source": "llm"}` (kept in `raw_extraction`). Step names and `progress()` calls are unchanged.

- **The table:** a row labelled Marks (or Max Marks) with numbers in at least two columns, the row of component names above it (a "Weightage" row of percentages in between is skipped), and header rows above that — a top row naming the ICA / TEE ("Internal Continuous Assessment (ICA) (50 Marks)", "ICA (50 Marks) (Marks scaled to 50) | … | TEE (100 marks) (Marks scaled to 50)") and any group rows ("Class Tests (20 Marks) | Term-work (30 Marks)"). It must also say "Assessment Component" (or name the ICA).
- **Each column with a number in the marks row is one component**, never merged with its neighbour (P0-7): name as printed on one line (`printed_name`: "Class\nTest-\n2" → "Class Test-2"; a word broken across lines in a narrow cell, "Particip / ation", is joined when the joined word occurs in the document's text), marks, **group** = the nearest labelled header cell above it below the top row, marks in brackets dropped ("Class Tests", "Term-work"). pdfplumber writes a merged cell as its text then None cells, so a header spans to the right over None; an empty top cell over a component with marks continues the span on its left (SQA's last ICA column).
- **Rows stored** (`course_policies.assessment_scheme`, the same JSON shape, no migration): one per component `{"assessment_type": name, "weightage": "10 marks", "rules": "", "group": "Term-work"}`, then the ICA total (`"50 marks"`) and the TEE (`"100 marks scaled to 50"`, from the table's TEE column, else from the text "Term End Examination (TEE) – (100 marks scaled down to 50)"). Types are not stored: the name rules every scheme row uses give them (`assessment_scheme.map_assessment_type`; "CT-1" / "CT 2" now read as Mid-Term). Cards are made exactly as before: none for the TEE (DEC-91) or the ICA total (DEC-95); the ICA total check (NEW-15) compares the components with it.
- **DM CP** (page 8): Class Test-1 10, Class Test-2 10 (group Class Tests), Tutorial 10, Class Participation 10, Presentation based on Application 10 (group Term-work), ICA 50 and TEE 100 → 50 with no card. **SQA CP** (page 8): Lab Performance (Report Submissions) 10, Class Test (Test1) 10, Mini Project (Review paper writing)(Group activity max 3) 10, Class Test (Test2) 10, Class Participation (Group Discussion, Class Assignments) 5, Case Study Presentation 5, ICA 50, TEE 100 → 50; no group row.
- **Review and workbook:** the CP review's Assessment scheme step has a **Group** column (text; editable in the row editor, `PATCH / POST …/assessment-scheme` `group`, stored only when not empty); the class workbook's "Assessment Tools(List)" has a **Category** column with it.

### 2.3c-2 CP POs and CO-PO mapping: read by code (M3.5, QF-5, NEW-04, NEW-05, NEW-07, DEC-114)

The "Program outcomes" and "CO-PO mapping" steps of `parse_cp_ai` read the document by code first; the LLM call of each runs only when that finds nothing (step names and `progress()` calls unchanged). `parsed_data` records `program_outcomes_source` ("text", "regex" or "llm"), `mapping_source` (`{"source": "table", "page"}` or `{"source": "llm"}`) and `mapping_legend`.

- **POs** (`modules/cp/po_text.read_pos`, pure): one PO per item starting a line, after an optional list number — "1. PO1: Engineering Knowledge: Apply …" (DM), "1. PO-1 An ability to apply …" (SQA, no colon), "2.2.1 PO-1: …", "PO 1 - …", "PO1. …"; codes normalised to PO1…PO12. The description runs to the next PO item or the end of the list (a numbered heading, or a line about the mapping, a legend, a PSO / SO / CO, "Program Specific", "Course Outcome", "Semester"), joined across line breaks; a title such as "Engineering Knowledge:" stays in it; page headers / footers (a line repeated on 3+ pages) and bare page numbers inside it are dropped. Used only when the codes are a clean run PO1..POn (no gap, n >= 6; a repeat of the list later ends it); otherwise the LLM call runs as before (the older `extract_po_pso_candidates` regex still fills POs it is confident about). Provenance: method "regex" with the text.
- **PSOs: unchanged in M3.5.** They still come from the PSO regex of `extract_po_pso_candidates`; when the PO list is read by code the LLM call is skipped, so a PSO list that regex is not confident about is empty (on the DM and SQA CPs the LLM returned no PSOs either). The PSO rule (keep a PSO with a definition or a mapped cell) is later.
- **Mapping** (`modules/cp/mapping_table.read_mapping_table`, pure; the table found with `prompts/mapping_prompt.find_co_po_tables` / `_find_header_row`): each header code (PO1, PO-1, PO-\n1, PSO…) mapped to its column, merged headers covering their spacer columns; rows start with a CO code (CO-1, CO1). A row whose CO label sits right of the others (pdfplumber puts an empty cell before "CO-3" on the SQA CP) is shifted back by that offset. Values: 1–3 or L / M / H (always L = 1, M = 2, H = 3), empty or "-" = no link; any other value (a tick, a word) → the table is not read and the LLM reads it. Read when at least one CO row has a value. Cells under PSO columns are returned like PO cells, as before (a PSO cell is saved only when that PSO exists).
- **Legend** (`read_legend`): "Mapping Levels: 3: high, 2: medium, 1: low" / "High (3)" → standard, kept; "1- High, 2-Medium, 3-Low" → reversed: digits converted 1 ↔ 3, the printed value stays in provenance `original_value` and the legend in `source_text` ("CO1: PO1 = 1 (legend: …; stored as 3 = High)"); letters ("M- Medium mapping H- High mapping L-Low mapping") need no legend. Digits with no legend → read as 3 = High.
- **Review checks** (warnings, the CO-PO mapping step): `MAPPING_LEGEND_REVERSED` "This course policy's legend says 1 = High. AttainX uses 3 = High, so the levels were flipped — check the CO-PO mapping step." and `MAPPING_LEGEND_MISSING` "No mapping legend found; levels read as 3 = High." (from `raw_extraction.mapping_legend.status`).
- **Effect** (bench, qwen2.5:7b): DM 310 s → 124 s, SQA 136 s → 82 s; two LLM calls left (course details, COs); scores unchanged (DM 100%, SQA 97.1% — PSO1 missing, out of scope).

### 2.3d Measuring CP extraction: bench_cp and the baseline (M3.4)

- **Bench** (from `backend/`, needs Ollama, ~5–10 min a CP): `python -m scripts.bench_cp <pdf> --expected <expected.json> [--record] [--out report.md]` — the QP bench's pattern: checks Ollama, runs the real `process_cp`, prints time per step and per LLM call (prompt / output tokens, seconds from Ollama), where the scheme came from (table page or LLM), the accuracy table and a last line `time Xs · score Y%`. Exit 0 always.
- **Measuring hook:** `modules/cp/llm_client.collect_metrics()` / `parse_content` — the same as the QP client's (off by default; requests, parsing and logging unchanged).
- **Expected files:** `backend/tests/fixtures/cp/DM_CP.expected.json` and `SQA_CP.expected.json` — `{name, pdf, course: {name, code}, cos: [{code, text_starts}], pos, psos, mapping: [{co, po, strength}], scheme: [{name, type, marks, group, makes_card}], co_map: [{component, co_codes}] (DM), legend (as printed), baseline_score, needs_check}`, drafted from the PDFs with pdfplumber (the SQA mapping's letters placed by word positions, L = 1, M = 2, H = 3).
- **Scoring** (`modules/cp/cp_scoring.py`, shared by the bench and the test): course name and code; COs (number and start of the text); POs and PSOs by code; mapping cells with the right strength; scheme rows matched by name (`assessment_co_map.match_name`) with marks, type (rows that make a card), group and card / no card read as the review reads them; the CO × assessment table. An extra PO, cell or scheme row counts as one wrong item. Overall % = all items right / all items.
- **Recording and replay:** `--record` saves the PDF text, tables and every raw LLM answer with its step to `backend/tests/fixtures/cp/<name>.recorded.json` and fills `baseline_score` when null. `tests/test_m34_cp_baseline.py` replays them (each step takes the answers recorded for it; no Ollama, no PDF), asserts the score >= `baseline_score` and that the scheme rows are all right (P0-7); without a recording those tests are skipped with the command.

### 2.3e Unreadable PDFs fail fast; duplicate codes (M3.6, T2.6, B-24, B-25)

- **Before any LLM call** (`shared/pdf_utils.pdf_text_problem`, PyMuPDF): a PDF that needs a password → 422 "This PDF is password-protected. Upload a copy without a password."; fewer than **30 non-space characters a page on average** (`MIN_TEXT_CHARS_PER_PAGE`; the test_cp / test_qp files have 463–1,752 a page on average and at least 124 on any page, a scan has none or a stamped page number) → 422 "This PDF has no readable text (it may be a scanned image). Upload a PDF with selectable text."; a file that cannot be opened or has no page → 422 "This PDF could not be read. Check the file and upload it again." A PDF with only an owner password opens and is fine. No OCR (DEC-75).
- **Where:** `upload_security.require_readable_pdf`, at the end of `validate_pdf_upload` — so for the CP upload / replace, the QP upload / replace and "Add another set", after the T5.1 checks and before a job is queued (no job, no LLM call) — and again in the worker (`extract_course_policy` / `extract_questions`, before the Ollama check), so a job queued earlier fails with the same message. `process_cp` / `process_qp` also refuse an empty text, so the LLM is never asked about one.
- **Tests:** conftest's autouse `pdf_text_checks` skips the check for the tests that upload stub bytes ("%PDF-1.4 fake") with the extraction patched; a test that requests `real_pdf_checks` keeps it. Synthetic samples: `backend/tests/fixtures/pdfs/scanned_sample.pdf` (one image page, no text layer) and `encrypted_sample.pdf` (one text page, password `test`).
- **Duplicate CO / PO / PSO codes (B-25)** (`course_policy_service.dedupe_outcomes`, when an extraction is saved): codes compared by kind + number (`review_validation.code_key`: "CO2" = "CO-2" = "CO 2"); the first is kept, later ones dropped — their id and text in the kept row's provenance (`duplicates_dropped`) and in `raw_extraction.duplicate_outcome_codes`. Mapping cells are matched to outcomes by kind + number too, so a cell on a dropped duplicate (or written "CO-2" / "PO 3") goes to the kept code; one cell per pair, the first. Review warning `DUPLICATE_CODE` "CO2 appears twice in the course policy; the first one was kept. Check the COs step." ("… Check the POs & PSOs step." for a PO / PSO), opening that step. No database error (and no 502) any more.

### 2.4 Error Handling & Retries

The `requests.post` call to Ollama currently lacks exponential backoff or retry logic. If the local GPU is saturated, the request fails permanently.

**Timeouts and honest errors (M3.2 follow-up):** both LLM clients (`modules/cp/llm_client.py`, `modules/qp/llm_client.py`) connect with a 5 s limit and wait up to `OLLAMA_TIMEOUT_SECONDS` (`.env`, default 900) for the answer. A connection error (retried once) raises `LLMUnavailableError` "Could not reach Ollama at 127.0.0.1:11434 — is `ollama serve` running?"; a read timeout (not retried: it would only double the wait) raises `AIExtractionError` "The model took longer than N s to answer. Try again, or raise OLLAMA_TIMEOUT_SECONDS.". Both are service errors, so the failed job shows the same message.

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
- **Time limits:** Background extraction jobs running longer than 30 minutes (`JOB_TIMEOUT_MINUTES=30`) are failed during heartbeat checks with "Extraction took too long. Try again.". Request-time marks spreadsheet parsing is bounded by a 60-second execution timeout (`MARKS_PARSE_TIMEOUT_SECONDS=60`), returning 422 on timeout.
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
| 2026-10-22 | M3.1: QP bench (`scripts/bench_qp.py`), measuring hook in `modules/qp/llm_client.py` (off by default), expected files for MTT1_25_A / B, shared scorer `modules/qp/qp_scoring.py`, replay test with P0 xfails. No change to extraction. |
| 2026-10-22 | M3.2 + M3.3 (DEC-111): prompt asks for every heading, no CO in the example; deterministic post-pass `modules/qp/qp_text_rules.py` (numbering, tag lines with CO / BL / marks, choice rule + k); `QuestionRecord.bloom_levels` / `choose_count`; validator skips headings. Replay: A 100%, B 100%. |
| 2026-10-22 | M3.2 follow-up: the QP prompt asks for scorable items only (headings from the post-pass); LLM read timeout `OLLAMA_TIMEOUT_SECONDS` (default 900, connect 5 s) with honest timeout / unreachable messages. |
| 2026-10-22 | M3.4 (P0-7, NEW-18, DEC-113): the CP evaluation scheme is read from the PDF table by code (`modules/cp/scheme_table.py`: one component per column, group headings, ICA total and TEE rows; the LLM only without a table); `group` on scheme rows (review Group column, workbook Category); "CT-n" typed Mid-Term; CP bench `scripts/bench_cp.py`, measuring hook in `modules/cp/llm_client.py`, scorer `modules/cp/cp_scoring.py`, expected files for the DM and SQA CPs, replay test. |
| 2026-10-22 | M3.5 (QF-5, NEW-04, NEW-05, NEW-07; DEC-114): POs read from the text by code (`modules/cp/po_text.py`, clean run PO1..POn, n >= 6), the CO-PO mapping table read by code (`modules/cp/mapping_table.py`: row offsets corrected, L / M / H and digits, legend normalised to 3 = High with the original in provenance); the LLM "Program outcomes" and "CO-PO mapping" calls only as fallbacks; review warnings `MAPPING_LEGEND_REVERSED` / `MAPPING_LEGEND_MISSING`. PSOs unchanged. Bench: DM 310 → 124 s, SQA 136 → 82 s, scores unchanged. |
| 2026-10-23 | M3.6 (T2.6-1, T2.6-2, T2.6-4; B-24, B-25): scanned (< 30 non-space characters a page), password-protected and corrupt PDFs refused with 422 at upload and again in the worker, before any LLM call (`pdf_utils.pdf_text_problem`, `upload_security.require_readable_pdf`); the pipelines refuse an empty text; duplicate CO / PO / PSO codes keep the first (`dedupe_outcomes`), mapping cells follow, review warning `DUPLICATE_CODE`; worker timeout message without "enter it manually" (DEC-94). |
