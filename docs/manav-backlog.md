# Manav's backlog (backend)

Tasks owned by Manav. IDs match docs/PLAN.md. When a task is done: tick it here, set its status in PLAN.md, add a PLAN.md Done-log row, and update the module doc it changed (How it works now + Implementation timeline). T0.2 is covered (T0.2a + T1.3), so QF-4 is next.

| ID | Task | Priority | Status | Notes |
|---|---|---|---|---|
| T0.2 | Non-blocking extraction; Ollama optional at startup | Critical | DONE (2026-10-12) | Covered by T0.2a (Ollama) and T1.3 (background jobs); nothing left for Manav |
| QF-4 | Faster CP extraction (NEW-06, NEW-07) | High | TODO | Do first; keep the `progress(...)` calls (see T0.2 note) |
| QF-5 | CO-PO mapping accuracy (NEW-04, NEW-05) | High | TODO | |
| T0.11b | Merge the two llm_client.py copies (URL, model, context configurable); replace print with logging there (S-07) | Medium | TODO | Moved from T0.11 |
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
- [ ] Replace `print` with `logging.getLogger(__name__)` across the LLM client, ensuring raw LLM responses and document texts are never logged (S-07)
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
