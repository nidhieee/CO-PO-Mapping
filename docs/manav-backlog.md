# Manav's backlog (backend)

Tasks owned by Manav. IDs match docs/PLAN.md. When a task is done: tick it here, set its status in PLAN.md, add a PLAN.md Done-log row, and update the module doc it changed (How it works now + Implementation timeline). T0.2 is covered (T0.2a + T1.3), so QF-4 is next.

## P0 — highest priority (blocks real use)

QP extraction problems found on the DM MT-1 paper. Test file for all of them: `test_qp/MTT1_25_A.pdf` (and `MTT1_25_B.pdf`, the other set). Symptoms are as reported from testing the paper in the app; the agent did not re-run the PDF. Structure: Q1 compulsory — Q1(a)(i)–(iv) 0.5 marks each, Q1(b)(i)–(ii) 1 mark each; "Attempt any two questions from the remaining" — Q2, Q3, Q4, each (a) and (b) 1.5 marks; total 10; tags printed as "CO-1", "BL-3". The save path (`services/question_service._save_extracted_questions`, T2.3b) already copes with some of this, but the extraction should return the information itself. A synthetic copy of the structure is in `backend/tests/test_t23b_qp_structure.py` (`MT1_PAPER`).

| # | Problem | Symptom on MTT1_25_A.pdf | Expected result |
|---|---|---|---|
| P0-1 | **QP-HIER** — parents dropped, no parent links, the CO printed on a parent heading lost (details below) | Only sub-parts come back (Q1(a)(i)…, Q2(a), Q2(b)…), no Q1 / Q2 rows; a CO written beside "Q2" (not beside Q2(a)/(b)) is gone, so those sub-parts have `co_ids: []` | Each parent heading returned too (marks null is fine) with its `co_ids` and `choice_group`, or its CO copied onto its sub-parts; `question_no` kept in the source's "Q1(a)(i)" form so the hierarchy can be read |
| P0-2 | CO tags like "CO-1" not reliably extracted | Some questions come back with `co_ids: []` although "CO-1" / "CO-2" is printed next to them | Every printed tag returned (any spelling: "CO-1", "CO 1", "(CO1)"); `_normalize_co_id` turns them into "CO1" |
| P0-3 | Q1(b)(ii) missing | The last sub-part of Q1(b) is not in the output, so Q1 adds up to 3 instead of 4 | Every scorable item returned: 6 sub-parts under Q1, 2 under each of Q2–Q4 (12 leaves, 10 marks with the choice) |
| P0-4 | Nested numbering Q1(a)(i) fragile | Reported as fragile on this paper: three-level numbers are not reliably returned as printed, and a wrong or skipped level puts a sub-part under the wrong parent (the save path reads the hierarchy from `question_no`) | `question_no` exactly as printed, every level kept: "Q1(a)(i)" |
| P0-5 | Choice rule at question level, with k | The instruction is not reliably turned into the same `choice_group` on Q2, Q3 and Q4 at question level; the "two" cannot be returned at all (`QuestionRecord` has no field for it) | `is_compulsory: true` on Q1; the same `choice_group` on Q2, Q3 and Q4 (question level); the number to answer returned too (e.g. a new `choose_count: 2`), so the review can pre-fill "any 2" |
| P0-6 | Capture BL tags | "BL-3" (Bloom's level) printed beside each question is dropped; `QuestionRecord` has no field for it | A `bloom_level` per question ("BL-3" → 3), null when not printed; we add the column and the review field when it arrives |

## T2.6 More robust extraction — PDF only, no OCR/DOCX (DEC-75)

Scope set on 2026-10-15 (decided by Nidhi on the mentor's advice): course policies and question papers are PDF only; no OCR (`ocrmypdf` / Tesseract) and no DOCX conversion. Fixes B-24 and B-25.

| # | Task | Expected result |
|---|---|---|
| T2.6-1 | Detect scanned or empty PDFs (no readable text) | The job fails before the LLM is called, with "This PDF has no readable text. Enter it manually." — the teacher then uses "Enter manually" (DEC-73). Never call the LLM on empty text (B-24). |
| T2.6-2 | Report encrypted PDFs clearly | A clear message that the PDF is password-protected (and to upload an unprotected copy or enter it manually), instead of empty text. |
| T2.6-3 | Set A/B papers | Detect multi-set question papers and handle them as decided in D-8 (still open). |
| T2.6-4 | Duplicate CO/PO codes (B-25) | The CP validator reports a repeated code instead of the insert failing; compare by type + number like the review checks ("CO1" = "CO-1", T2.4). |
| T2.6-5 | Confidence scores | A confidence per extracted field, stored with its provenance (see PROV-1). |
| T2.6-6 | Accuracy check | Measure extraction against verified documents (e.g. DM MT-1, the course policies already verified) and report it per field. |

## Other tasks

| ID | Task | Priority | Status | Notes |
|---|---|---|---|---|
| T0.2 | Non-blocking extraction; Ollama optional at startup | Critical | DONE (2026-10-12) | Covered by T0.2a (Ollama) and T1.3 (background jobs); nothing left for Manav |
| QF-4 | Faster CP extraction (NEW-06, NEW-07) | High | TODO | Do first; keep the `progress(...)` calls (see T0.2 note) |
| QF-5 | CO-PO mapping accuracy (NEW-04, NEW-05) | High | TODO | |
| T0.11b | Merge the two llm_client.py copies (URL, model, context configurable); replace print with logging there (S-07) | Medium | TODO | Moved from T0.11. **Logging part done by QF-6 (2026-10-15)**, see below |
| QP-HIER | QP extraction drops parent headings (and the CO printed beside them) and returns no parent links (found on DM MT-1, T2.3b) | **P0** | TODO | P0-1 above; details below |
| T2.6 | More robust extraction — PDF only, no OCR/DOCX (DEC-75) | Medium | TODO | Items T2.6-1…6 above |
| PROV-1 | Extraction should pass page/source_text per field into provenance (columns added in T1.2) | Medium | TODO | With or after QF-4 / QF-5 |

## T0.2 Non-blocking extraction; Ollama optional at startup
*Fixes B-16, B-19.*
- [x] ~~Upload handlers `async def` → plain `def`; read the upload synchronously with the size cap~~ — covered by T1.3 (2026-10-12): the CP and QP upload handlers no longer extract. They check the request and queue a job (the database and Ollama checks run in the threadpool), so they return in well under a second.
- [x] ~~Don't hold a DB session during LLM calls (load → close → extract → save in a new transaction)~~ — covered by T1.3: the worker reads what it needs, closes the session, extracts, then saves in a new transaction (`backend/worker/runner.py`).
- [x] ~~Process-wide semaphore(1) around LLM calls~~ — covered by T1.3: one worker process runs one job at a time, so only one extraction talks to Ollama.
- [x] Stop launching `ollama serve`; add `/health/llm`; extraction endpoints return 503 when Ollama is down (done by Nidhi 2026-10-12 as T0.2a)
- **Files:** `routes/course_policies.py`, `routes/questions.py`, `routes/marks.py`, `main.py`, `services/course_policy_service.py`, `services/question_service.py`, `modules/*/llm_client.py`
- Tests: ~~`GET /courses` < 200 ms during an extraction~~ (not written: extraction now runs in the worker process, not in the API); ~~app starts without Ollama~~ (covered by `tests/test_t02a_llm.py`, T0.2a)
- *Nothing is left with Manav here.* Not covered, and not an LLM call: the marks upload (`routes/marks.py`) still parses its Excel file inside the request.
- **What T1.3 changed in `modules/cp` and `modules/qp` (keep it when you touch these files for QF-4 / QF-5):** `process_cp`, `parse_cp_ai`, `process_qp` and `parse_qp_ai` take an optional `progress=None` callback and call it with the step name as each step starts — CP: "Reading PDF", "Course details", "Course outcomes", "Program outcomes", "CO-PO mapping", "Assessment scheme"; QP: "Reading PDF", "Questions", "CO tags". The worker turns these into the job's `step` / `step_index` (names must match `CP_STEPS` / `QP_STEPS` in `services/job_service.py`; an unknown name is ignored). No extraction logic was changed. If QF-4 merges, drops or reorders calls, keep one `progress(...)` call per step that still exists and tell Nidhi if the step list changes.
- `services/llm_health.py` (`require_llm()`, called before queueing and again by the worker right before extracting) reads the model name and server from `modules/cp/llm_client.py`, so keep that in mind when merging the two clients (T0.11b).

## QF-4 Faster CP extraction and QF-5 CO-PO mapping accuracy
### 1. What we measured
Smoke test on 2026-10-10: Add Class with the MPMC course policy (Course_policy.pdf, Microprocessor and Microcontroller, 702CO0C009, 15 pages). Ollama qwen2.5:7b (Q4_K_M, 4.36 GB) on an RTX 3050 Laptop GPU with 4 GB VRAM; Ryzen 7 7435HS; 16 GB RAM.

| Call # (in order) | Prompt tokens | Output tokens | Wall time | Probably extracts |
|---|---|---|---|---|
| 1 | 6,892 | 117 | 42 s | metadata |
| 2 | 6,773 | 155 | 52 s | COs |
| 3 | 7,296 | 627 | 3 m 13 s | POs (12 full descriptions) |
| 4 | 7,517 | 143 | 48 s | CO-PO mapping |
| 5 | 6,872 | 472 | 1 m 50 s | assessment scheme |
| Total | | | ≈ 7.5 min | |

The "probably extracts" column assumes the call order metadata → COs → POs → mapping → scheme; confirm against the code.

From the Ollama log:
- "offloaded 11/29 layers to GPU": the model doesn't fit in 4 GB, so 18 layers run on the CPU.
- Context is -c 16384 (OLLAMA_NUM_CTX); its KV cache takes 896 MB, pushing more layers onto the CPU.
- Prompt processing is fine (~700–850 tokens/s, ~10 s per call). Generation is the bottleneck: 3.3–4.8 tokens/s, so time ≈ number of output tokens.
- Prompt cache reuse is near zero (lcp = 70): each call shares only ~70 tokens of prefix with the previous one, so the 7k-token document is re-processed every time.

### 2. Root causes
1. Too many output tokens. Call 3 writes out all 12 PO descriptions (627 tokens ≈ 3 min). POs are standard NBA wording and shouldn't need the LLM.
2. The PO regex (likely) misses this CP's format: "2.2.1 PO-1: Engineering knowledge: Apply …" (section number before PO-1, and a hyphen). If the regex expects "PO1" at line start, it falls through to the LLM.
3. Every call gets the whole document, when each needs one section (COs ~5 lines; mapping table ~6 lines).
4. Model + context too big for the GPU, so most of the model runs on the CPU.

### 3. Fixes, in order (one at a time, re-measure after each)
- Step 0 – Measure. Log per call: name, prompt chars/tokens, output tokens, seconds (Ollama response fields prompt_eval_count, eval_count, total_duration). Add backend/scripts/bench_cp.py <pdf> that runs extraction and prints the table above plus the extracted COs/POs/mapping. Keep the MPMC PDF's correct values as the expected output.
- Step 1 – Deterministic POs and PSOs (biggest win, ~3 min). Regex accepts optional section numbers and separators: "2.2.1 PO-1:", "PO1:", "PO 1 -", "PO-1.", title on the same line. If it finds the expected count (normally 12), skip the LLM call. Keep a lookup table of the 12 standard NBA POs; if a CP gives only codes, fill text from it and mark the source "standard". Empty PSOs (this CP has "PSO-1:" and "PSO-2:" with no text) come back empty, never invented.
- Step 2 – Section slicing. Cut the text by headings (Course Outcomes, Program Outcomes, CO-PO Mapping, Assessment and Evaluation Scheme) and send each call only its section, plus the first ~1 page for metadata. Expected prompts: ~0.5–1.5k tokens instead of ~7k. If a heading isn't found, fall back to the full text and log it.
- Step 3 – Smaller context and output caps. With sliced prompts set num_ctx to 4096 (configurable via OLLAMA_NUM_CTX) so more layers fit on the GPU. Set num_predict per call (e.g. COs 300, mapping 400). Keep temperature 0; use Ollama's format "json" (or a JSON schema) for compact output with no prose.
- Step 4 – Try a smaller model. Benchmark qwen2.5:3b (≈2 GB, fits fully on the GPU) vs 7b on the CPs in test_cp/, comparing speed and field-by-field accuracy. Make the model configurable (OLLAMA_MODEL) and record which model ran. See D-13 in docs/shared_decisions.md (hosted model allowed or not).
- Step 5 – Combine calls where safe (e.g. metadata + COs) only if accuracy holds.
- Out of scope: background jobs with progress (T1.3).

### 4. Mapping accuracy (QF-5)
MPMC CP mapping table (page 4):

| | PO1 | PO2 | PO3 | PO4 | PO5 | PO9 | PO10 | PO12 |
|---|---|---|---|---|---|---|---|---|
| CO1 | 2 | | 2 | | | | 2 | |
| CO2 | | | 3 | 2 | | | | 1 |
| CO3 | 2 | 2 | | | | | | |
| CO4 | | | 1 | 1 | 1 | 1 | | 1 |

That is 13 filled cells, but co_po_mappings holds 12 rows for this policy (NEW-04). Find the missing pair with (adjust column names if they differ):

```sql
SELECT co.code AS co, po.code AS po, m.strength
FROM co_po_mappings m
JOIN course_outcomes co ON co.id = m.co_id
JOIN program_outcomes po ON po.id = m.po_id
WHERE m.course_policy_id = '<policy id>'
ORDER BY co.code, po.code;
```
Then find where the cell is lost: table extraction (pdfplumber), the code-alignment step, or the LLM notation step.

Reversed legend (NEW-05): under the table the CP says "Mapping Levels: 1- High, 2-Medium, 3-Low", the reverse of the usual NBA scale (3 = High). Raw numbers are stored, so CO2→PO3 ("3 = Low") currently counts as strong. Fix:
- Parse the legend line; normalize to one internal scale (3 = High, 1 = Low); keep the original value and legend in provenance.
- No legend found → assume the standard scale and add a validation warning.
- Unusual legend (like this one) → add a warning so the teacher confirms it in review. The team decides whether this legend is intentional (D-18 in docs/shared_decisions.md).

### 5. Done when
- MPMC CP extracts in ≤ 90 seconds on the 4 GB GPU (target; report the actual time).
- Output matches the hand-checked values: 4 COs, 12 POs, 0 PSO texts, 13 mapping cells with normalized strengths, and the scheme (CT1 10, CT2 10, Project 15, Lab 10, Lab Exam + Viva 5, TEE 100 → 50).
- Other CPs in test_cp/ are no less accurate than before.
- Per-call timings are logged; bench_cp.py is committed.
- docs/parsing.md updated (How it works now + Implementation timeline); QF-4 / QF-5 ticked in docs/PLAN.md with a Done-log row.

## T0.11b Merge the two llm_client.py copies (URL, model, context configurable); replace print with logging there (S-07)
- [ ] Consolidate duplicate LLM client implementations (`backend/modules/cp/llm_client.py` and `backend/modules/qp/llm_client.py`) into a unified client (e.g. `backend/services/llm_client.py` or `backend/shared/llm_client.py`)
- [ ] Make URL (`OLLAMA_BASE_URL`), model name (`OLLAMA_MODEL`), and context window (`OLLAMA_NUM_CTX`) configurable via environment variables / configuration
- [x] Replace `print` with logging across the LLM client, ensuring raw LLM responses and document texts are never logged (S-07) — **done in QF-6 (2026-10-15), heads-up Manav: both `modules/cp/llm_client.py` and `modules/qp/llm_client.py` changed.** Every `print` (raw answer, invalid JSON, Ollama error body) is now a `logger.debug` with sizes / status only (loggers `attainx.cp.llm`, `attainx.qp.llm`); request and parsing logic unchanged. Keep it that way when merging the two copies; `backend/tests/test_qf6_unicode_logging.py` checks that nothing is printed and no document text is logged (it calls the real `generate_json` with `requests.post` faked, so update its patch targets if the client moves).
- [ ] Update CP and QP parser callers to import and use the consolidated client

## PROV-1 Extraction should pass page/source_text per field into provenance (columns added in T1.2)

T1.2 added a nullable JSONB `provenance` column to `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, `co_po_mappings` and `questions`:

```json
{"method": "llm" | "regex" | "table" | "manual", "page": 4, "source_text": "CO1: PO6 = H", "original_value": "H"}
```

Today `process_cp` / `process_qp` return only the parsed values, so `backend/services/provenance.py` has to work the method out afterwards by re-running `extract_cp`, `extract_po_pso_candidates` and `extract_matrix_pairs` on the same file. `page` is known only for mapping cells read from the table; `source_text` only for those and for regex POs. Everything from the LLM has `page: null`, `source_text: null`.

- [ ] `process_cp` returns, per CO / PO / PSO / mapping cell, the method used and (where known) the page and the source text (at most 500 characters)
- [ ] `process_qp` returns the page and source text for each question
- [ ] For the legend fix in QF-5, keep the original cell value and the legend in provenance (`original_value`)
- [ ] `services/provenance.py` then reads these instead of re-running the helpers (Nidhi's side; tell her the shape)
- Done when: every extracted row's provenance has a page, and the PDF is read once per upload.

## QP-HIER Parent headings, their COs and parent links in QP extraction (found in T2.3b, 2026-10-15)

Found on the DM MT-1 paper (Q1(a)(i–iv), Q1(b)(i–ii); "attempt any two of the remaining" Q2–Q4 with (a)/(b) parts; COs printed as "CO-1"):
- `modules/qp/qp_parser_ai.build_qp_prompt` rule 6 tells the LLM to emit only the deepest level that has marks and never the parent. A CO printed beside the parent ("Q2 … CO-2", not beside Q2(a)/(b)) is dropped with the parent, so the sub-parts come back with `co_ids: []`. Suggest: keep emitting the parent as a heading entry (marks null) with its `co_ids` and `choice_group`, or copy a parent's CO onto its sub-parts in the output. Since T2.3b the save path (`services/question_service._save_extracted_questions`) already uses a heading with marks null: its text becomes the parent row's text and its COs go to the untagged sub-parts.
- No parent link is returned; the save path now derives it from the numbering, so keep `question_no` in the source's "Q1(a)(i)" form.
- `choice_group` should be the same label on every question (or sub-part) of one choice; the group suggestion compares labels loosely (case / punctuation ignored).

