# Manav's plan

## 1. Purpose

Manav owns extraction, attainment accuracy, testing and hardening. Nidhi's track is done (DEC-103).
`docs/PLAN.md` stays the master record; this file is the order of work. Task details are in `docs/manav-backlog.md`.

## 2. How we work

- One task at a time, in the order below.
- Every agent prompt says: **don't start the servers or the worker, don't commit, don't run `alembic upgrade`.**
- Tests: run the new / affected test files with `-x --timeout=120`, then the full suite once with `-x --timeout=300`. Nothing sleeps for real (mock the clock).
- Verify: `python -m compileall -q backend`, `npx tsc --noEmit` and `npx eslint .` in `frontend/` (0 errors).
- After each task: tick it here, add a PLAN.md Done-log row, update the module doc (How it works now + Implementation timeline), add a DEC row in `shared_decisions.md` ("decided by Manav").
- UI: lucide-react icons only; keep the current design.

## 3. Status legend

`TODO` · `IN PROGRESS` · `DONE (date)` · `BLOCKED (reason)`

## 4. Phases

### Phase 1 — Baseline · DONE

**M1.1 Environment and migrations** · DONE
- [x] `alembic current` = head (check only; don't upgrade from an agent)
- [x] `.env` has `TEMPLATE_SIGNING_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DEV_SEED_PASSWORD`
- [x] `pytest-timeout` installed; full suite green

**M1.2 T5.1-TESTS: no slow or sleeping tests** · DONE · T5.1
- [x] `test_t51_upload_hardening.py` passes in seconds; no real `time.sleep` / rate-limit waits

**M1.3 NEW-10 login 401 on a second laptop** · DONE (2026-10-21) · NEW-10
- [x] 60 s clock-skew leeway in `auth/tokens.py`; one WARNING per 401; email collision → 409

### Phase 2 — Finish the pipeline

**M2.1 Full-flow browser test** · DONE · T4.2, T4.4, T3.4
- [x] class → CP → QP → marks template → marks → Generate → class report (manav-start §4)
- [x] T4.2 + T4.4 checks (manav-backlog §a), T3.4 marks-correction checks (manav-backlog §c)
- [x] Bugs logged in PLAN.md §3c as NEW-11 … NEW-18

**M2.2 App bugs in review screens and workspace** · DONE (2026-10-22) · NEW-11 … NEW-15
- [x] NEW-11 optional group label derived from its members ("Q2–Q4" / "Q2, Q4"), suggestions too; no free-text name
- [x] NEW-12 extraction notice: "You can leave this page. Extraction continues in the background."
- [x] NEW-13 question order follows question number after an add or renumber (DEC-104); extraction save too; per-assessment report follows display_order
- [x] NEW-14 unique React keys in `ValidationPanel`; marks validation drops exact duplicate issues
- [x] NEW-15 ICA row shown as "Total · no card"; CP review warning `SCHEME_TOTAL_MISMATCH`

**M2.3 Reports: live formulas, outcomes, decimals** · DONE (2026-10-22) · NEW-16, NEW-17
- [x] Reports write live formulas, not values (NEW-16)
- [x] No SO / PSO section when the CP has none; POs in natural order (PO1, PO2 … PO10) (NEW-17)
- [x] Percentages to 2 decimals
- Done when: both reports open with live formulas and the outcome lists match the CP.

**M2.3b DLD-style attainment tables** · DONE (2026-10-22) · DEC-105
- [x] Question block and CO summary in the DLD layout, in both reports (per-assessment: one `Attainment` sheet)
- [x] Class workbook `ICA: all assessments` table with the weighted average = the dashboard's class CO %
- [x] COs in number order; template used for styling only (its formulas have mistakes)
- Done when: both reports show the template's tables with the engine's numbers.

**M2.3c Question order by number, attempt rule per question** · DONE (2026-10-22) · NEW-19, NEW-20 · DEC-106, DEC-107
- [x] NEW-19 every list of questions read in number order (API, QP review, workspace table, template, marks grid, calculation, both reports); a verified paper needs no unlock
- [x] NEW-19 up / down arrows swap numbers with the neighbouring sibling, sub-parts included; marks, CO tags and groups follow the question; old templates still upload (columns matched by id)
- [x] NEW-20 attempts per top-level question (engine v3): absent left out, answered question's blanks = 0, compulsory blank = 0, fully blank optional = not attempted; `PARTLY_ABSENT` warning
- [x] NEW-20 helper columns `Absent` / `Attempted <Qn>` in both workbooks; pycel matches the engine
- Done when: the leaves of one top-level question show the same attempting count in the app and both reports.

**M2.4 CP §4.4 CO × assessment table** · DONE (2026-10-22) · DEC-108, DEC-109 · migration `b7e4c2a9d361` (not applied)
- [x] §4.4 table read from the PDF without an LLM, stored as `course_policies.assessment_co_map`, edited in the CP review's scheme step
- [x] COs for no-paper cards come from §4.4 (fallback all COs); cards with verified marks or results held, with a warning
- [x] Warning when a QP tag is outside the §4.4 COs for that assessment; scheme-vs-table warnings
- [x] Attempt helper columns moved to a hidden `Workings` sheet in both reports
- Done when: marks-only cards test the §4.4 COs, not all COs.

**M2.4b Small fixes** · DONE (2026-10-22) · NEW-21, NEW-22, NEW-23
- [x] NEW-21 no-paper card box shows its COs (table / all / set on the card)
- [x] NEW-22 marks screens use the M2.3c blank rule; preview Attempted by the engine; no-paper CO column lists the card's COs
- [x] NEW-23 only connection errors are 503; missing column → 500 + "run python -m alembic upgrade head" in the log; startup schema check
- [x] QP total-marks warning hints at optional groups when there is none
- Done when: the screens say what the engine does and a schema mismatch is reported as one.

**M2.5 Set A/B papers** · DONE (2026-10-22) · T2.6-3, D-8 → DEC-110 · migration `c3f8a1d6e924` (not applied)
- [x] Set markers detected in the text or file name; a PDF with several sets is split and each extracted
- [x] "Add another set" (job mode add_set, saved to `qp_sets` only); remove a set; replace clears; verified locks
- [x] Structure differences block verify (`QP_SET_STRUCTURE`); CO differences warn (`QP_SET_CO_DIFF`)
- [x] Review: Sets bar and Compare sets panel; template note and report line
- Done when: an A/B paper uploads without mixing sets.

**M2.5b Per-student set** · DONE (2026-10-22) · DEC-112 (supersedes DEC-110's Set A rule) · migration `e2b7c5a9f413` (not applied)
- [x] Engine v4: each student scored with their own set's CO tags; one set = v3 exactly
- [x] `student_mark_sets`; cascades; marks template Set column (required with marks), preview counts per set
- [x] Marks review: Set dropdown, Add student asks for the set; edit API accepts it
- [x] QP review: another set's CO tags editable (chips); CO difference is an info note
- [x] Both workbooks: Set column, QMap per set, COUNTIFS / SUMIFS per-set table, CO summary averages it
- [x] verify_attainment.py: same rule, "Every student has a set"
- Done when: a Set B student counts toward Set B's COs in the app, both workbooks and the verify script.

**M2.6 Attainment numbers** · IN PROGRESS (tooling DONE 2026-10-22) · ATTAIN-VERIFY, NEW-08, B-06, NEW-24
- [x] Tooling: `python -m scripts.verify_attainment --class <slug>` — second opinion vs stored vs dashboard vs both workbooks (pycel), B-06 / TEE / ICA / engine-version checks
- [x] NEW-24: a missing migration is recognised through any statement error; worker errors de-duplicated with back-off
- [x] M2.6b: clearer output — SKIPPED with reasons (pycel hint), cards without a calculation listed, partial class workbook checked
- [ ] Run it on one real class (Manav) and compare with `docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx`
- [x] Fixture tests for the 40% threshold, blank / AB, assessment CO %, class CO %, PO / PSO % (test_t41, test_m23c, test_m26)
- [ ] Resolve the two `engine.py` locations (`modules/attainment`, `services/attainment`)
- [ ] Recheck NEW-08 with the 83-student class; close the B-06 follow-up
- [x] ICA and TEE never count in attainment (checked by the script)
- Done when: all three give the same numbers, one engine remains, NEW-08 and B-06 are DONE.

**M2.7a Class report download 404** · DONE (2026-10-23) · NEW-25
- [x] Every download through `apiClient.apiDownload` (API base URL + token); class report, per-assessment report, marks template
- [x] Backend download route pinned by tests (xlsx, file name, owner / admin, 401 without a token)
- Done when: "Generate class report" saves the workbook from the class dashboard.

**M2.7b Class report final format (sheets + design)** · DONE (2026-10-23) · NEW-26
- [x] Details sheets scroll: freeze only rows 1–2 (NEW-26)
- [x] Consolidated table: each card's block in its own colour (template green, yellow, orange, blue, grey)
- [x] Overall CO table + charts "CO Attainment" and "CO Attainment through Direct Access Tool" on CO Attainment Analysis
- Done when: the class workbook matches the agreed format.

**Phase 2 end: full suite run by Manav** · TODO
- [ ] `python -m pytest` (whole suite) on the migrated database before Phase 3

### Phase 3 — Correct LLM output

Test files: `test_qp/MTT1_25_A.pdf`, `MTT1_25_B.pdf`, `test_cp/`.

**M3.1 bench_qp and recorded fixtures** · TOOLING DONE (2026-10-22); recordings pending Manav's run
- [x] `backend/scripts/bench_qp.py <pdf> --expected … [--record]` (timings per step and LLM call + accuracy vs expected)
- [x] Expected files for MTT1_25_A/B (`backend/tests/fixtures/qp/`); confirm their `needs_check` items against the PDFs
- [x] Regression test on recorded LLM responses (`tests/test_m31_qp_baseline.py`, no Ollama), P0-1…P0-6 as strict xfails
- [ ] Record both papers (Manav) and fill the Baselines table below
- Done when: the regression test runs in CI without Ollama.

Baselines (fill after the recorded runs):

| Paper | Model | Time (s) | Output tokens | Score % | Leaves | Date |
|---|---|---|---|---|---|---|
| MTT1_25_A | qwen2.5:7b | 257 | 1,392 | 79.1 | 11/12 | 2026-10-22 (bench, before M3.2) |
| MTT1_25_A | qwen2.5:7b (replay of that recording) | – | – | 100.0 | 12/12 | 2026-10-22 (after M3.2/M3.3 post-pass) |
| MTT1_25_B | qwen2.5:7b | 231 | 1,303 | 71.7 | 12/12 | 2026-10-22 (bench, before M3.2) |
| MTT1_25_B | qwen2.5:7b (replay of that recording) | – | – | 100.0 | 12/12 | 2026-10-22 (after M3.2/M3.3 post-pass) |
| MTT1_25_A | qwen2.5:7b | 157.5 | 1,067 | 100.0 | 12/12 | 2026-10-22 (bench, M3.2 follow-up: leaves-only prompt + post-pass) |
| MTT1_25_B | qwen2.5:7b | 177.0 | 1,237 | 100.0 | 12/12 | 2026-10-22 (bench, M3.2 follow-up: leaves-only prompt + post-pass) |
| DM_CP (CP) | qwen2.5:7b | 310 | – | 100.0 | – | 2026-10-22 (bench, M3.4: scheme from the table; 4 LLM calls) |
| SQA_CP (CP) | qwen2.5:7b | 136 | – | 97.1 | – | 2026-10-22 (bench, M3.4: scheme from the table; 4 LLM calls) |
| DM_CP (CP) | qwen2.5:7b | 124.0 | 395 | 100.0 | – | 2026-10-22 (bench, M3.5: POs and mapping by code; 2 LLM calls) |
| SQA_CP (CP) | qwen2.5:7b | 81.8 | 231 | 97.1 | – | 2026-10-22 (bench, M3.5: POs and mapping by code; 2 LLM calls; PSO1 missing, out of scope) |

**M3.2 QP structure** · DONE (tooling 2026-10-22; pending Manav's bench) · P0-1, P0-3, P0-4, QP-HIER
- [x] Remove `"co_ids": ["CO1"]` from the example in `qp_parser_ai.build_qp_prompt`
- [x] Keep parent headings (marks null) with their COs and `choice_group` (prompt + post-pass)
- [x] `question_no` exactly as printed ("Q1(a)(i)")
- [x] Every leaf returned (MT-1: 12 leaves, Q1(b)(ii) included) — the post-pass adds what the LLM misses
- Done when: MT-1 A and B give every parent and leaf with the right numbering.

**M3.3 QP choice rule, CO spellings, BL** · DONE (tooling 2026-10-22; pending Manav's bench) · P0-5, P0-2, P0-6 · migration `d9a4f7c2e815` (not applied)
- [x] Same `choice_group` on Q2–Q4 and `choose_count` (k); `is_compulsory` on Q1; the group is created on save (DEC-111)
- [x] Every printed CO tag read ("CO-1", "CO 1", "(CO1)") — from the tag line
- [x] `bloom_levels` on `QuestionRecord`, saved with a migration; review shows and edits BL
- Done when: MT-1 needs no CO, choice or BL edits in review.

**M3.4 CP scheme structure** · DONE (2026-10-22; CP bench recordings pending) · P0-7, NEW-18 → DEC-113
- [x] DM CP scheme keeps Tutorial (10) and Class Participation (10) separate, each with the right type (`modules/cp/scheme_table.py`, the table read by code; LLM fallback)
- [x] "Class tests" / "Term-work" group headings read as groups, not ignored (`group` on scheme rows; review Group column; workbook Category)
- [x] CP bench `scripts/bench_cp.py`, scorer `modules/cp/cp_scoring.py`, expected files DM_CP / SQA_CP, replay test `tests/test_m34_cp_baseline.py`
- [ ] Record both CPs with `--record` and fill the CP rows of the Baselines table (Ollama was not running)
- Done when: the DM CP makes every card with the right type and the scheme adds up to ICA.

**M3.5 Mapping accuracy** · DONE (2026-10-22; MPMC re-check pending) · QF-5, NEW-04, NEW-05, NEW-07, D-18 → DEC-114
- [x] POs read from the text by code (`modules/cp/po_text.py`), the LLM PO call only as fallback (NEW-07)
- [x] The CO-PO mapping table read by code (`modules/cp/mapping_table.py`: row offsets corrected, L / M / H and 1–3), the LLM mapping call only as fallback
- [x] Parse the legend; normalize to 3 = High; warn when missing or reversed (`MAPPING_LEGEND_REVERSED` / `MAPPING_LEGEND_MISSING`)
- [ ] Find and fix the missing 13th MPMC mapping cell — check on the MPMC PDF (not in test_cp/) with the table reader
- PSO rule (keep a PSO with a definition or a mapped cell) — later
- Done when: MPMC gives 13 cells with normalized strengths.

**M3.6 Unreadable PDFs and duplicate codes** · DONE (2026-10-23) · T2.6-1, T2.6-2, T2.6-4, B-24, B-25
- [x] Scanned / empty, encrypted and corrupt PDFs fail before the LLM is called — 422 at upload and again in the worker — with a clear message (no "enter it manually", DEC-94)
- [x] A repeated code (type + number, "CO1" = "CO-1") keeps the first, with a review warning DUPLICATE_CODE, instead of the insert failing
- Samples: `backend/tests/fixtures/pdfs/scanned_sample.pdf`, `encrypted_sample.pdf` (synthetic)
- Done when: each case has a test; a duplicate shows as a review error, not a 500.

**M3.7 Provenance, confidence and accuracy** · TODO · PROV-1, T2.6-5, T2.6-6
- [ ] `process_cp` / `process_qp` return method, page and source text (≤ 500 chars) per row; legend and original value kept for mapping cells
- [ ] Confidence per extracted field, stored with provenance
- [ ] Per-field accuracy against verified documents (DM MT-1, verified CPs) in `docs/parsing.md`
- Done when: every extracted row has a page, the PDF is read once per upload, and the accuracy report is written.

### Phase 4 — Optimize time

Re-run the benchmarks after every change; accuracy may not drop.

**M4.1 One LLM client** · TODO · T0.11b, S-07
- [ ] One client replacing `modules/cp/llm_client.py` and `modules/qp/llm_client.py`; URL, model and `num_ctx` from `.env`
- [ ] Per-call timing logs; no document text logged (keep `test_qf6_unicode_logging.py` green)
- Done when: CP and QP both use the one client and `llm_health` reads from it.

**M4.2 bench_cp and baseline timings** · TODO · QF-4 step 0
- [x] `backend/scripts/bench_cp.py <pdf>` prints the per-call table and the accuracy per category (done in M3.4)
- Done when: baseline CP and QP times are recorded in the Done log.

**M4.3 QP speed** · TODO
- [ ] Target ≤ 90 s per paper (now 5+ min)
- Done when: MT-1 A extracts in ≤ 90 s with M3.1's accuracy.

**M4.4 POs by regex** · TODO · QF-4 step 1, NEW-07
- [ ] Regex accepts "2.2.1 PO-1:", "PO1:", "PO 1 -", "PO-1."
- [ ] Standard NBA PO lookup when only codes are given; empty PSOs stay empty
- Done when: MPMC POs come without an LLM call.

**M4.5 CP slicing** · TODO · QF-4 steps 2–3
- [ ] Each call gets only its section (fallback to full text, logged); `num_ctx` 4096, `num_predict` per call, JSON format
- Done when: the MPMC CP extracts in ≤ 90 s and accuracy holds.

**M4.6 3b vs 7b** · TODO · QF-4 step 4, D-13
- [ ] Benchmark qwen2.5:3b vs 7b on `test_cp/` and `test_qp/`: speed and per-field accuracy
- Done when: the model choice is recorded as a DEC.

### Phase 5 — Hardening

**M5.1 T5.2 Privacy and retention** · TODO · T5.2, S-09, D-14
- [ ] Retention periods for source files, marks and reports
- [ ] DPDP Act 2023 notes; access logged; no student data sent to the LLM
- Done when: retention rules are written down and enforced or scheduled.

**M5.2 T5.3 Performance** · TODO · T5.3
- [ ] Count API calls per page; add a dashboard summary endpoint
- [ ] Indexes and pagination (audit log, marks)
- [ ] Load seed 300 students × 40 questions × 10 assessments; check on a throttled network
- Done when: main pages respond in < 200 ms under the load seed.

### Phase 6 — Wrap-up

**M6.1 Cleanup** · TODO · B-26, B-27, H-1, H-2, OPS-01
- [ ] Migration dropping `qp_manual_started_at` and the course / class `display_name` columns
- [x] Remove leftover "enter it manually" text (worker timeout message, FAQ) — done in M3.6 (the FAQ had none left)
- [ ] Fix stale PLAN.md statuses (B-26, B-27, H-1, H-2, OPS-01)
- Done when: no dead columns or manual-entry text remain.

**M6.2 Final regression and docs** · TODO
- [ ] Full-flow browser regression
- [ ] `scripts/reset_data.py` runs cleanly on synthetic data
- [ ] Final docs pass
- Done when: the full flow works from a fresh reset.

## 5. Decisions pending

| ID | Question | Blocks |
|---|---|---|
| D-13 | Local Ollama only, or hosted model allowed? | M4.6 (model choice) |
| D-18 | Is "1 = High, 3 = Low" in the MPMC CP intentional? | M3.5 (legend handling) |
| D-14 | Report retention period (and other retention rules) | M5.1 |
| D-9 | One CP shared by all divisions? Proposed: future scope | Nothing in this plan ("Copy CP to other divisions" stays out) |

## 6. Done log

| Date | Task | What changed | By |
|---|---|---|---|
| 2026-10-22 | M2.2 | NEW-11 … NEW-15: derived group labels, background-extraction notice, question-number order (DEC-104), unique validation keys and de-duplicated marks issues, ICA total row and `SCHEME_TOTAL_MISMATCH` | Agent |
| 2026-10-22 | M2.3 | NEW-16, NEW-17: per-assessment report as live formulas (Marks, QMap, Settings sheets); class workbook threshold from one cell, PO / PSO formulas on every row; no-PSO handling and natural PO order in both reports, the APIs and the UI; `0.00` on % cells | Agent |
| 2026-10-22 | M2.3b | DLD-style attainment tables in both reports: question block + CO summary (only the COs tested), ICA weighted table in the class workbook, COs in number order; template for styling only (DEC-105) | Agent |
| 2026-10-22 | M2.3c | NEW-19, NEW-20: questions in number order everywhere, arrows swap numbers (DEC-106); attempts per top-level question, engine v3, helper columns in both workbooks (DEC-107) | Agent |
| 2026-10-22 | M2.4 | §4.4 CO × assessment table (read, stored, edited; no-paper cards follow; QP and CP warnings; DEC-108; migration b7e4c2a9d361 not applied); attempt helper columns on a hidden Workings sheet (DEC-109) | Agent |
| 2026-10-22 | M2.4b | NEW-21 card COs text, NEW-22 marks wording / preview counts / COs, NEW-23 honest DB errors + startup schema check, optional-group hint | Agent |
| 2026-10-22 | M2.5 | Set A / B papers on one card (DEC-110, D-8 answered): detection, add / remove sets, comparison, review panel, template note; migration c3f8a1d6e924 not applied | Agent |
| 2026-10-22 | M2.6 (tooling) | `scripts/verify_attainment.py` (end-to-end check, read-only); NEW-24 missing migration recognised, worker back-off; results on a real class pending | Agent |
| 2026-10-22 | M2.6b | verify script: SKIPPED with reasons, cards without a calculation, partial class workbook | Agent |
| 2026-10-22 | M2.5b | Per-student set (DEC-112): engine v4, `student_mark_sets` (migration e2b7c5a9f413, not applied), template Set column, review grid / Add student set, set CO tags editable, both workbooks per-set COUNTIFS / SUMIFS, verify script rule + set check | Agent |
| 2026-10-22 | M3.4 | CP scheme table read by code (DEC-113; P0-7, NEW-18): scheme_table.py, groups, Category column, CP bench + scorer + replay test; bench recordings pending (Ollama not running) | Agent |
| 2026-10-22 | M3.5 | POs and CO-PO mapping read by code (DEC-114): po_text.py, mapping_table.py, legend normalised with review warnings; DM 124 s / 100%, SQA 82 s / 97.1% | Agent |
| 2026-10-23 | M2.7a | NEW-25: class report download through `apiClient.apiDownload` (base URL + token); all downloads moved to it | Agent |
| 2026-10-23 | M2.7b | Class workbook: Details freeze `A3` (NEW-26), coloured card blocks, overall CO table + 2 charts | Agent |
| 2026-10-23 | M3.6 | Unreadable / encrypted / corrupt PDFs refused before the LLM (upload + worker); duplicate codes keep the first with DUPLICATE_CODE; timeout message without manual entry | Agent |
| 2026-10-23 | NEW-27 | CI fix: deterministic card order (`services/card_order.py`) everywhere cards of a class are listed; test fixtures give cards an explicit order | Agent |
| 2026-10-23 | — | Class page follows course-policy card order (no alphabetical re-sort in DataProvider) | Agent |
| 2026-10-22 | M3.1 (tooling) | QP bench, expected files, shared scorer, replay test with P0 xfails; recordings pending | Agent |
| 2026-10-22 | M3.2 + M3.3 | Prompt (headings, no CO1 example), deterministic post-pass (numbering, tags, choice rule), BL levels + migration d9a4f7c2e815, group created from the stated rule; replay A and B 100% | Agent |
| 2026-10-22 | M3.2 follow-up | Leaves-only QP prompt (headings from the post-pass), OLLAMA_TIMEOUT_SECONDS with honest timeout messages; bench A 157.5 s / 100%, B 177.0 s / 100% (recorded) | Agent |
