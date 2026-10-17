# AttainX — Master Plan

*Started: 2026-10-10 · Living document: update it after every task.*

This is the **single source of truth** for what is done, what is broken and what comes next. It replaces the earlier status reports and incorporates the full audit evidence. How the system works right now lives in the module docs in `docs/`; decisions and open questions live in `docs/shared_decisions.md`.

## How to use this plan (humans and AI agents)

1. Read this file first, then the module doc in `docs/` for the area you are touching.
2. Work on **one task at a time**, in the order of the "Next up" list unless told otherwise.
3. When a task is finished: set its status, tick its subtasks, add one row to the **Done log** at the bottom, and add an entry to the affected module doc's Implementation Timeline.
4. If you find a new bug, add it to §3 with the next free `NEW-xx` ID before fixing it.
5. Before every push: no merge-conflict markers, `python -m compileall -q backend`, and `npx tsc --noEmit` in `frontend/` must all be clean.

**Status values:** `TODO` · `IN PROGRESS` · `BLOCKED (reason)` · `DONE (date)`

**Sizes:** S ≤ 2 days · M 3–5 days · L 6–10 days · XL > 10 days

---

## 1. Where we are (as of 2026-10-10)

- **Frontend ↔ backend:** wired. The frontend calls `/api/v1/...` through `services/apiClient.ts`; the `mock/` folder is gone; nothing calls the legacy `/extract`, `/attainment`, `/attainment/report` routes.
- **Database:** Supabase Postgres, reached only by FastAPI (SQLAlchemy via `DATABASE_URL`), schema managed by Alembic. ⚠ Currently testing against the Supabase project's **production** branch with test data (see OPS-01).
- **LLM:** Ollama `qwen2.5:7b` on a 4 GB RTX 3050. CP extraction works but takes **~7.5 minutes** (NEW-06).
- **Merge damage from the 30 Sept `uat` merge:** conflict markers in `qp/llm_client.py`, `EditAssessmentModal.tsx`, `AddClassModal.tsx` were resolved on 2026-10-10; grep, `compileall` and `tsc` are clean.
- **Smoke test:** got as far as creating a class with a CP. **Blocked at creating assessments** (NEW-01). QP upload, marks upload, Generate and Download are not yet tested.
- **Audit status (2026-09-30):** all findings B-01…B-28 and S-01…S-11 are still open. Nothing from the roadmap (T0.1…T5.4) is done yet except part of T0.7 (real API calls in place).

### Target architecture

The recommended direction (from the 2026-09-30 audit) is to make every stage a versioned, reviewable artifact:

> Upload → background extraction → **DRAFT** → human review/edit → **APPROVED (immutable)** → generate a marks template from the approved question set → upload the filled template (strict validation, dry run) → calculate with a config snapshot → formula-based attainment workbook with an audit trail.

```
Browser (Next.js + TanStack Query) ──JWT──▶ FastAPI API ─────────────▶ Postgres (Supabase, RLS as 2nd line)
                                              │ enqueue                   ▲  jobs table (FOR UPDATE SKIP LOCKED)
                                              ▼                           │
                                          Worker process ─────────────────┘──▶ LLM provider (Ollama; semaphore=1)
                                              └──────────────▶ Private object storage: sources, templates, reports
```

**Lifecycle of each artifact:**
```
CoursePolicy : UPLOADED → EXTRACTING → DRAFT ⇄ edits → APPROVED ──(revise)──▶ new DRAFT v+1 ; old → SUPERSEDED
                             └→ FAILED → retry | manual entry
QuestionSet  : same states; extraction requires the class's APPROVED CoursePolicy (pinned by id)
MarksUpload  : VALIDATING → INVALID (cell-level report) | READY (dry-run preview) → COMMITTED ; pinned to QuestionSet version
Calculation  : inputs = {CP version, QuestionSet version, MarksUpload, config snapshot, engine version} → input_hash
Report       : generated from one Calculation; stored; immutable; "regenerate" = new version
```

**Order of phases:** Phase 0: stabilize today's flow. Phase 1: user accounts, file storage, background jobs, versioning, audit log. Phase 2: CP/QP review. Phase 5 (part 1): T5.1 upload hardening. Then the **Marks & Attainment track** (§6): Phase 3: marks template, Phase 4: calculation engine v2 and reports. Followed by Phase 5 (part 2): T5.2–T5.4 (privacy, performance, deployment). Future scope: admin panel redesign (DEC-76, DEC-77).

---

## 2. Next up (in order)

1. **UX-03** Assessment modals and strict workspace upload order — DONE (2026-10-11)
   - **T0.14** Cascading deletes; archiving removed — DONE (2026-10-11)
   - **T0.15** Abbreviations, display choice and derived fields — DONE (2026-10-11)
   - **UX-04** Readable URLs and the modal close button — DONE (2026-10-12)
2. **T0.12** Pre-populate assessment scheme from CP — DONE (2026-10-11)
3. **H-2** Finish the smoke test; log anything new in §3
4. **OPS-02** One-command dev startup — DONE (2026-10-11)
5. **H-1** Commit the merge fix and agree a branch workflow
6. **Phase 1** Foundations (T1.1–T1.5)
   - **T1.1** Login and ownership (+ FEAT-02) — DONE (2026-10-12)
   - **T1.2** Review status + provenance — DONE (2026-10-12)
   - **UX-07** Profile page, Help/FAQ page, lucide-only icons, verification badges, colour tokens — DONE (2026-10-12)
   - **T1.3** Background extraction jobs — DONE (2026-10-12)
   - **T1.4** Source file storage — DROPPED (2026-10-12)
   - **T1.5** Audit log — DONE (2026-10-13)
   - **T1.6** Admin panel — DONE (2026-10-13)
7. **Phase 2** Human review of CP/QP (T2.1–T2.6)
   - **T2.1** Review / edit / approve APIs — DONE (2026-10-14)
   - **T2.2** Course Policy review page (+ UX-08 colours, UX-05 close button) — DONE (2026-10-14)
   - **T2.2b** Locked CP approval, step-by-step review, mapping counter, course sync — DONE (2026-10-14)
   - **T2.2c** CP review page fixes from testing (sticky footer/bar layout, no save buttons / Next saves step, CP academic year override, scheme cards sync / ICA card, i-verify confirm) — DONE (2026-10-14)
   - **T2.3** Question paper review modal + QP lock with admin-only unlock — DONE (2026-10-15)
   - **T2.3b** QP review fixes from DM MT-1 (CO tags by number, parents scored via sub-parts, top-level groups) — DONE (2026-10-15)
   - **T2.4** Workflow gates, marks verification, unlock clears results — DONE (2026-10-15)
   - **T2.5** Failed jobs visible until dismissed (2026-10-15); manual entry removed in T4.3 (2026-10-17, DEC-94); "Copy CP to other divisions" still open (D-9)
8. **Phase 5** Hardening — **T5.1** Upload hardening — DONE (2026-10-15)
9. **Marks & Attainment track** (§6: Phase 3, Phase 4, NEW-08, T0.5 B-06 follow-up) — DONE (2026-10-17)
   - **T3.1** Student roster — DROPPED (2026-10-16, DEC-81): the template upload is the roster
   - **T3.2** Marks template download + **T3.3** strict template upload (dry run) — DONE (2026-10-16)
   - **T3.4** Correct marks in the app before verifying — DONE (2026-10-16). **Phase 3 done**
   - **T4.1** Attainment engine v2 (DLD template method) + live class CO / PO attainment — DONE (2026-10-16); **T4.1b** fix: every CP scheme row makes a card except the TEE, marks-only cards test all COs by default — DONE (2026-10-16); **T4.3** fix: restore assessment-scheme card creation (no ICA, no TEE), remove manual entry, fix scroll freeze — DONE (2026-10-17); **T4.2** class attainment workbook — DONE (2026-10-17); **T4.4 (fix)** UI/UX fixes from full-flow test — DONE (2026-10-17).
   - **Nidhi's track complete after T4.4.**
10. **Handed to Manav (after T4.4)** — Remaining tasks handed to Manav (DEC-103; see `docs/manav-backlog.md`):
    - **End-to-end browser test of T4.2 + T4.4:** student counts on cards/class/course; card CO % after Generate; Attainment heading layout; template-only marks rejection; class report button gate; class report in Excel (sheets, live formulas, H/M/L mapping, final CO % = dashboard); quiz starts untagged with banner; CP overwrites course name/code (+ duplicate-code warning); wizard back arrow; no "COs tested" in the UI.
    - **T5.1 tests:** run the T5.1 test file(s) with `--timeout` and fix any slow/sleeping test.
    - **T3.4 browser checks:** in-app marks correction (cells, AB/blank, add/remove student, lock after verify, audit history without private values).
    - **ATTAIN-VERIFY, extraction P0 items (incl. P0-7 merged Tutorial/Class Participation columns & QP prompt "co_ids": ["CO1"] causing default CO1), CP §4.4 table, T2.6.**
    - **Phase 5 (cont.) Hardening (Owner: Manav):** T5.2 (privacy & retention), T5.3 (performance); T5.4 deployment removed (DEC-96); Demo prep dropped (DEC-103).

*Future scope (not planned):* Phase 6 Admin panel redesign (UX-09) moved to future scope (DEC-76); T4.5/T4.6 deferred.

**In parallel:** collect the §4 decisions (decided by the team (Nidhi, Manav)); D-1 and D-2 are answered (DEC-36, DEC-37) and T1.1 (login) is done. Manav owns QF-4, QF-5 (see docs/manav-backlog.md); T0.2's remaining items were covered by T1.3.

---

## 3. Bug and issue index

### 3a. Audit bugs — correctness (Audit of 2026-09-30)

| ID | Severity | Tag | Finding | Evidence | Fixed by | Status |
|---|---|---|---|---|---|---|
| B-01 | Critical | R | Marks: rows with a single letter a–h or roman numeral i–v are read as header rows (e.g. "Div" column A/B, student named "A"), so those students **silently disappear**. Test: 3 students with Div = A, A, B → only 1 imported. | [marks_extractor.py:75-81](../backend/modules/marks/marks_extractor.py#L75-L81) | T0.5 | DONE (2026-10-11) |
| B-02 | Critical | R | Any row without a student ID rejects the **whole** upload with "Could not find a student-identifier column". Examples: "Max Marks" row, blank spacer row, a footer. Legacy flow also counts Max Marks row as a student's score. | [marks_upload_service.py:81-90](../backend/services/marks_upload_service.py#L81-L90) | T0.5 | DONE (2026-10-11) |
| B-03 | Critical | C | Every QP upload **adds** a new question set; earlier ones are never removed. Workspace re-uploads QP on every Generate/retry. Which set's CO tags are used is undefined (ordered only by `display_order`). | [question_service.py:83-116](../backend/services/question_service.py#L83-L116), [page.tsx:108](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L108) | T0.4 | DONE (2026-10-11) |
| B-04 | High | L | Duplicate question sets checked against different CP versions mix CO lookup rows from both, can break FK and return unhandled 500. | [attainment_calc_service.py:84](../backend/services/attainment_calc_service.py#L84), [attainment.py:162](../backend/models/attainment.py#L162) | T0.4 | DONE (2026-10-11) |
| B-05 | Critical | R | Question IDs don't match between QP and marks: QP "1(a)", "Q.1", "1" never match marks "Q1(a)", "Q1". Marks columns without a leading "Q" ("1", "2(a)") aren't recognized. Two different `normalize_question_id` functions exist. | [marks_normalizer.py](../backend/modules/marks/marks_normalizer.py), [attainment_service.py:36-49](../backend/modules/attainment/attainment_service.py#L36-L49) | T0.5 | DONE (2026-10-11) |
| B-06 | High | C | A whole-question total column (e.g. "Q1" when paper has Q1(a) and Q1(b)) is thrown away at upload. The engine has a fallback for this but it can never run in the saved-data flow. Legacy and saved-data flows give different answers. | [marks_upload_service.py:121-129](../backend/services/marks_upload_service.py#L121-L129) | T0.5 | DONE (2026-10-11) |
| B-07 | Critical | R | FastAPI returns decimal fields as JSON strings ("66.7"), but frontend types them as numbers. `overallAttainmentPercentage` joins strings instead of adding them → **NaN%**. Every decimal field is affected. | [attainment.ts:58](../frontend/services/attainment.ts#L58) | T0.3 | DONE |
| B-08 | High | R | Report Mapping sheet has **no CO/PO/PSO IDs or strengths**; "Program Name" is blank. Generator reads keys `co_id`, `po_id`, `program_name` but CP schema produces `id` and `program`. Report uses raw AI output, not saved DB rows. | [report_generator.py:131](../backend/modules/report/report_generator.py#L131), [:162-175](../backend/modules/report/report_generator.py#L162-L175), [reports.py:38-41](../backend/routes/reports.py#L38-L41) | T0.6 | DONE (2026-10-11) |
| B-09 | High | R | Marks outside 0 to max are accepted and marked valid (99 on a 10-mark question, −3), and they count toward the threshold. | [marks_validator.py](../backend/modules/marks/marks_validator.py) | T0.5 | DONE (2026-10-11) |
| B-10 | Medium | R | Under pandas 3.0, a blank name cell becomes the literal text "nan", so the student is saved with the name "nan". | [marks_parser.py:141-149](../backend/modules/marks/marks_parser.py#L141-L149) | T0.5 | DONE (2026-10-11) |
| B-11 | Medium | C | Threshold is defined twice: `THRESHOLD_PCT = 40` stored on calculation, but hardcoded `0.40` is what's actually used. | [attainment_calc_service.py:61](../backend/services/attainment_calc_service.py#L61), [attainment_service.py:289](../backend/modules/attainment/attainment_service.py#L289) | T4.1 | FIXED (2026-10-16, T4.1): one constant `ATTAINMENT_THRESHOLD = 0.40` in `modules/attainment/engine.py`; the calculation stores 40 from it |
| B-12 | High | C | Optional ("attempt any N of M") questions are extracted as `choice_group` but never used in the calculation. Unattempted optional question entered as 0 counts as a fail. Excluding absent students ("AB") happens implicitly. | [marks_parser.py:63](../backend/modules/marks/marks_parser.py#L63) | T3.2, T4.1 | FIXED (2026-10-16, T4.1): blank and AB are not attempts and are left out; an unattempted optional question is left out; only leaves count |
| B-13 | Low | C | Each question's % is rounded to 1 decimal before CO average, so CO values can't be exactly reproduced by a spreadsheet formula. | attainment_service.py | T4.2 | FIXED (2026-10-16, T4.1): full precision stored, rounded to 2 decimals for display only |
| B-14 | Medium | C | In the report's Question Attainment sheet, a question tagged with several COs appears once per CO. | [report_service.py:52-63](../backend/services/report_service.py#L52-L63) | T0.6 | DONE (2026-10-11) |
| B-15 | Medium | C | Reports are written to a relative `output/reports` path (depends on working directory) on local disk. Every Download click generates and stores a new report. | [report_service.py:29](../backend/services/report_service.py#L29), [DownloadSection.tsx:24](../frontend/components/assessment-workspace/DownloadSection.tsx#L24) | T0.6 | DONE (2026-10-11) |
| B-16 | Critical | C | Upload routes are `async def` but call blocking LLM, pandas and DB code, which stalls the server's single event loop. **The entire API freezes** for every user during each extraction. | [course_policies.py:29-43](../backend/routes/course_policies.py#L29-L43), [questions.py:37](../backend/routes/questions.py#L37), [marks.py:41](../backend/routes/marks.py#L41) | T0.2, T1.3 | DONE (2026-10-12) for CP and QP: the upload only queues a job and the worker process extracts (T1.3). The marks upload still parses its Excel file inside the request (no LLM, seconds). |
| B-17 | High | C | CP and QP routes catch every `Exception` and re-raise as 502 "extraction failed" including raw error text. A missing class (should be 404), ownership mismatch (409), DB integrity error all appear as extraction failures. | [course_policies.py:40-43](../backend/routes/course_policies.py#L40-L43), [questions.py:52-55](../backend/routes/questions.py#L52-L55) | T0.3 | DONE |
| B-18 | High | R | Unexpected 500 errors go out without CORS headers, so the browser shows "Failed to fetch" instead of the error message. | [main.py:91-97](../backend/main.py#L91-L97) | T0.3 | DONE |
| B-19 | High | C | The API refuses to start unless Ollama is running, and it launches `ollama serve` itself. If Ollama isn't ready within 30 s, even plain CRUD endpoints are down. | [main.py:103-141](../backend/main.py#L103-L141) | T0.2a | DONE (2026-10-12) |
| B-20 | High | C | "Add class" creates the class, then uploads the CP. If extraction fails, the class exists in the DB but not in the UI, and retrying gives a 409. There's no UI to upload a CP for an existing class. | [DataProvider.tsx:295-310](../frontend/components/providers/DataProvider.tsx#L295-L310) | T0.8 | DONE (2026-10-11) |
| B-21 | High | C | Once any data exists, deletion is impossible. No delete endpoints for questions, course policies, students, calculations or reports; DB blocks deleting parents with children, so every class/assessment with an upload returns 409. | [assessment_service.py:70-81](../backend/services/assessment_service.py#L70-L81) | T0.8 | DONE (2026-10-11) |
| B-22 | Medium | C | Updating a course or class ignores `null`, so optional fields can't be cleared. `AssessmentUpdate.status` accepts any string. No length, non-negative or academic-year format checks. | [course_service.py:48-52](../backend/services/course_service.py#L48-L52), [assessment.py:21](../backend/schemas/assessment.py#L21) | T0.3 | DONE |
| B-23 | High | C | `requests` is missing from requirements. `.xls` files need `xlrd` which is neither listed nor installed (fail with "No sheets found"). No dependency versions pinned; pandas 3.0 upgrade caused B-10. | [requirements.txt](../backend/requirements.txt) | T0.1 | DONE |
| B-24 | High | C | PDF extractors swallow every error. Encrypted, corrupt or scanned PDFs produce empty text, but the LLM is still called on it (fabrication risk). No OCR — and none planned (DEC-75): T2.6 refuses such a PDF with "This PDF has no readable text. Enter it manually." and reports encrypted PDFs clearly. | [cp_extractor.py:20](../backend/modules/cp/cp_extractor.py#L20), [pdf_utils.py:18](../backend/shared/pdf_utils.py#L18) | T2.6 | TODO |
| B-25 | Medium | C | CP validator doesn't catch duplicate CO or PO codes. The DB then rejects the insert, which shows up as a 502 because of B-17. | [cp_validator.py](../backend/modules/cp/cp_validator.py) | T2.6 | TODO |
| B-26 | High | C | Workspace page: results lost on refresh even though they're saved; "Students" shows first question's count; max marks falls back to invented 100; QP/marks validation results never shown. | [page.tsx:228](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L228), [:309](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L309) | T0.7 | TODO |
| B-27 | Medium | C | The most recent CP is used automatically, even when it's still marked as needing review. | [page.tsx:93-94](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L93-L94) | T0.7 | TODO |
| B-28 | Low | C | Dead/half-built code: `_resolve_question_hierarchy` never called (wrongly groups "Q10(a)" under "Q1"); `generate_nba_workbook` never called; `shared/excel_utils.py` and `shared/text_normalizer.py` unused; duplicate `llm_client.py`. | [qp_parser_ai.py:143](../backend/modules/qp/qp_parser_ai.py#L143) | T0.11 | DONE |

### 3b. Audit security issues (Audit of 2026-09-30)

| ID | Severity | Tag | Finding | Fixed by | Status |
|---|---|---|---|---|---|
| S-01 | Critical | C | No login and no permission checks. Every course, class, student and mark can be read and changed by anyone who can reach the API. | T1.1 | DONE (2026-10-12) |
| S-02 | High | C | The optional API key is set as `NEXT_PUBLIC_API_KEY`, which Next.js bakes into browser JavaScript (public). Also compared with a non-constant-time check. Evidence: [main.py:49-57](../backend/main.py#L49-L57), [apiClient.ts:8](../frontend/services/apiClient.ts#L8) | T0.9, T1.1 | DONE (2026-10-12) — the API key is removed; requests carry the user's Supabase access token |
| S-03 | High | C | Legacy `/extract`, `/attainment`, `/attainment/report` routes skip the API key. `/attainment` writes one shared report file; `/attainment/report` serves it to anyone (data leak). These routes also trigger unlimited LLM work. Evidence: [main.py:170-275](../backend/main.py#L170-L275) | T0.9 | DONE (2026-10-11) |
| S-04 | High | C | No rate limits or concurrency caps on LLM work. Together with B-16, a handful of uploads can take the service down. | T5.1 | DONE (2026-10-15) |
| S-05 | Medium | C/L | File checks look only at the extension. 20 MB limit applies to compressed upload; a small `.xlsx` can expand far larger (zip bomb). Untrusted PDFs and spreadsheets parsed inside the API process with no timeouts. | T5.1 | DONE (2026-10-15) |
| S-06 | Medium | C | Internal error text is sent to users (B-17). | T0.3 | DONE |
| S-07 | Medium | C | Raw LLM responses and Ollama error bodies are `print`ed, so document content ends up in logs. No structured logging and no request IDs. Evidence: [llm_client.py:87-104](../backend/modules/cp/llm_client.py#L87-L104) | QF-6 (no document text printed or logged: both `llm_client.py` log only sizes and status at DEBUG), T5.4 (structured logs, request IDs) | PARTLY FIXED (2026-10-15) |
| S-08 | Low | L | Text inside an uploaded document could try to steer the extraction (prompt injection). Damage is limited because output is just data, and human review mitigates it further. | T2.1 | TODO |
| S-09 | Medium | C | Student personal data (IDs, names, marks) has no access control, no audit log and no retention policy. Generated reports sit on disk with no authentication. | T5.2 | TODO |
| S-10 | Medium | L | Check whether Row Level Security is enabled on Supabase tables. If a Supabase public key is ever used from the frontend, tables without RLS would be exposed. | T1.1 | DONE (2026-10-12) — migration `d5c2a8f4e961` enables RLS (no policies) on every table |
| S-11 | Low | C | Allowed origins are hardcoded to localhost, with no production config. `next.config.ts` sets no security headers (CSP, etc.). | T5.4 | TODO |

### 3c. New issues found after the audit

| ID | Severity | Finding | Fixed by | Status |
|---|---|---|---|---|
| NEW-01 | Critical | Creating an assessment doesn't save it to the database; the class page shows "No assessments found". Suspected cause: the 30 Sept conflict-resolution commit `0625d04` removed code from `AddAssessmentModal.tsx`. | QF-1 | DONE |
| NEW-02 | Medium | Class/course/assessment pages show the UUID as title and breadcrumb when the backend is unreachable (they fall back to the URL segment) | QF-2 | DONE |
| NEW-03 | High | "Total Students: 58" shows on a class with no assessments and no marks uploaded, so it can't be real. Hardcoded or derived from fake data. | QF-2 | DONE |
| NEW-04 | High | CO-PO mapping missing a cell: the MPMC CP's mapping table has 13 filled cells, `co_po_mappings` has 12 rows. | QF-5 | TODO |
| NEW-05 | High | The MPMC CP's legend says "1-High, 2-Medium, 3-Low" (reverse of the usual 3 = High). Raw numbers are stored, so a "Low" (3) link is treated as strong. The legend isn't read or flagged. | QF-5 | TODO |
| NEW-06 | High | CP extraction takes ~7.5 min (5 LLM calls: 42 s, 52 s, 3 m 13 s, 48 s, 1 m 50 s). Only 11/29 model layers fit on the 4 GB GPU; every call resends the full ~7k-token CP. | QF-4 | TODO |
| NEW-07 | Medium | (Likely) The PO regex misses "2.2.1 PO-1: …" numbering, so POs fall through to a slow LLM call (the 3 m 13 s one). | QF-4 | TODO |
| UX-01 | Medium | No warning that class creation takes minutes; users may close the page mid-extraction. | QF-3 / T0.8 | DONE (2026-10-11) |
| UX-02 | Low | Loading screen is too plain and gives no sense of progress. | QF-3 / T0.8 | DONE (2026-10-11) |
| UX-03 | Medium | Add/Edit Assessment modals clip the date picker and dropdowns; the workspace lets marks be uploaded before questions and doesn't distinguish a selected file from a saved one; a redundant "Regenerate Report" button sits next to Download. | UX-03 | DONE (2026-10-11) |
| UX-04 | Medium | URLs show UUIDs in the address bar (unreadable, unshareable); the modal close button's background only appears on hover and flashes red. | UX-04 | DONE (2026-10-12) |
| UX-05 | Low | Close (×) rotation still lags; fix later | T2.2 (CSS-only hover, `transform` the only transitioned property, 300 ms ease-out, icon only); 200 ms ease-out since T2.2b | DONE (2026-10-14) |
| UX-08 | Low | Colours: the stats / info card gradient should run dark (top-left) → base (bottom-right) with the dark end derived from the base, not a second hex; the brand red should be #B22222. | T2.2 (DEC-50, DEC-51) | DONE (2026-10-14) |
| UX-07 | Low | Profile page, Help/FAQ page, lucide-only icons, verification badges, colour tokens: the account lived in a modal with a mock "Save Changes" and dead Help buttons; the brand red was hard-coded in ~30 components. | UX-07 | DONE (2026-10-12) |
| NEW-08 | High | Marks import counts 79 students; the DM MT-1 marks sheet (DM-final-MT1-in-format.xlsx) has 83. Investigate in the Marks & Attainment track. Also: extracted question count/IDs did not match the QP (DM MT-1). Note (T3.2): with the strict template no row is skipped silently — every row with a SAP ID or marks is saved or reported with its cell, and the columns are the verified paper's leaf questions; the heuristic parser that lost rows is off the route. Still to re-check with the real DM MT-1 marks in the template. | Marks & Attainment track (§6), T3.2 | PARTLY FIXED (2026-10-16) |
| QF-6 | High | QP extraction crashed on Windows with `UnicodeEncodeError: 'charmap' codec can't encode character '\u2212'` at `print(content)` in `modules/qp/llm_client.py` (the console is cp1252, and the raw LLM answer held a "−"). Both `llm_client.py` (cp, qp) now log only sizes / status (`logger.debug`, S-07) and print nothing; `scripts/dev.mjs` starts the backend and worker with `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8`. | QF-6 | DONE (2026-10-15) |
| NEW-09 | Medium | DB errors during CP upload were reported as extraction failures: a dropped database connection during a CP or QP upload returned 502 "Course Policy extraction failed. Please check the document…", sending the teacher to re-check a good PDF. Now 503 "Database unavailable, please try again". | T1.2 | DONE (2026-10-12) |
| FEAT-01 | Medium | Assessment components in the CP (e.g. Class Test 1/2, Project, Lab, Lab Exam + Viva, TEE) should automatically become assessment cards with their marks. The scheme is already extracted into `course_policies.assessment_scheme` but unused. | T0.12 | DONE (2026-10-11) |
| FEAT-02 | Medium | Dev seed users for testing login (see T1.1). | T1.1 | DONE (2026-10-12) |
| OPS-01 | Medium | Development and testing currently hit the Supabase **production** branch. Create a separate dev project/branch before any real data is entered. | H-4 | TODO |
| OPS-02 | Medium | No single command to start the dev stack; Ollama model location differs per machine | OPS-02 | DONE (2026-10-11) |

### 3d. Broken or incomplete features (Audit of 2026-09-30)

| Feature | State | Evidence | Fixed by |
|---|---|---|---|
| Human review of CP/QP | Not built. The "needs review" status is set but never used. | [course_policy_service.py:81](../backend/services/course_policy_service.py#L81), [qp_schema.py:19](../backend/modules/qp/qp_schema.py#L19) | T2.1 |
| ~~Quiz "Map Questions" dialog~~ | ~~Mock data: fixed questions 1–12 × CO1–6.~~ Gone: the file no longer exists (checked in T2.3, no reference left); CO tags are edited in the question paper review modal. | — | T2.3 (DONE 2026-10-15) |
| Class dashboard CO/PO charts | Real values since T4.1: the class dashboard's Attainment section (CO % cards, PO / PSO %, "based on N of M assessments") from `GET /classes/{id}/attainment`. Charts and a course overview are still T4.5. | `components/class-dashboard/AttainmentSection.tsx` | T4.1 (DONE 2026-10-16), T4.5 |
| PO/PSO attainment | Computed on read from the class CO % and the CP's mapping strengths (DEC-88). | `services/class_attainment_service.py` | T4.1 (DONE 2026-10-16) |
| Rollups across assessments | Class CO % = weighted average by the CP scheme marks (DEC-87). | `services/class_attainment_service.py` | T4.1 (DONE 2026-10-16) |
| Marks-only assessments (Project, etc.) | Their Marks column counts for the COs tested on the card: all the CP's COs by default, editable in Edit assessment (DEC-93). | `assessment_service.set_default_cos`, `CosTestedPicker.tsx` | T4.1, T4.1b (DONE 2026-10-16) |
| Viewing, history and re-upload of a CP | Backend supports it; no UI, no way to upload CP for an existing class (B-20) | services/classes.ts | T0.8 |
| Student roster | Created / updated by saving the marks template, keyed by SAP ID within the class (T3.2, DEC-79); no separate roster (T3.1 dropped, DEC-81). | student_service.py, marks_template_service.py | T3.2 (DONE) |
| History of marks uploads, calculations and reports | Backend supports it; no UI | routes | T4.4 |
| Original uploaded files | `storage_path` is never set; can't review source or re-run extraction | services | — (T1.4 dropped, DEC-41: originals are not kept) |
| `template_version`, `file_hash`, `parent_question_id` | Database columns that are never written | services | — (not part of the reduced T1.2) |
| NBA 12-sheet workbook | Builder exists but is never called. References template file not in repo. | [report_generator.py:606](../backend/modules/report/report_generator.py#L606) | T4.4 |
| Average marks per question | Not shown; the workspace table now shows attempted, attained and % per question (T4.1) | WorkspaceTablesSection.tsx | T4.2 |
| Profile, sign-out, help | Profile is a page (`/profile`: name, email, role, member since, change password, sign out) and Help is a searchable FAQ page (`/help`) since UX-07 (2026-10-12). | `app/(teacher)/profile`, `app/(teacher)/help` | T1.1, UX-07 |
| ~~DOCX papers~~; multi-set papers | Sample files include both but pipeline only accepts PDFs and assumes a single set. DOCX will not be supported (DEC-75: PDF only); multi-set papers remain (D-8). | [questions.py:43](../backend/routes/questions.py#L43) | T2.6 (multi-set only) |
| Legacy one-shot pipeline | Duplicates the `/api/v1` flow and behaves differently (B-06) | main.py | T0.9 |

---

## 4. Decisions needed (decided by the team (Nidhi, Manav))

> Moved to docs/shared_decisions.md. See that file for open and answered questions.

---

## 5. Tasks

### Housekeeping

**H-1 Commit the merge fix and agree a branch workflow** · Critical · S · Owner: Nidhi · Status: IN PROGRESS
- [x] Resolve conflict markers in 3 files; grep / compileall / tsc clean
- [ ] Commit on the shared integration branch (agree which: `uat` or `main`)
- [ ] Team rule: pull before merge; run the three checks before every push

**H-2 End-to-end smoke test** · High · S · Owner: Nidhi · Status: BLOCKED (NEW-01)
- [x] Course create, class + CP upload (found NEW-02…NEW-07, UX-01/02)
- [ ] Assessment create → QP upload → marks upload → Generate → refresh → Download → class dashboard
- [ ] Record anything unexpected as NEW-xx in §3

**H-3 Docs cleanup** · Medium · S · Owner: Nidhi · Status: DONE (2026-10-10)
- [x] Consolidated all docs into the 9-file structure
- [x] Remove superseded plan/status docs

**H-4 Separate dev database (OPS-01)** · Medium · S · Owner: Nidhi · Status: DROPPED (2026-10-11): no separate dev/test DB; tests roll back, data wiped with scripts/reset_data.py before the demo
- [x] Decision DEC-26: no separate Supabase project/branch needed
- [x] Pytest harness runs within connection-level transactional rollback (connection + savepoint rollback, leaving zero rows behind)
- [x] `backend/scripts/reset_data.py` truncates all application tables safely before demo runs

**OPS-02 One-command dev startup** · Medium · S · Owner: Agent · Status: DONE (2026-10-11)
- [x] Root `package.json` (private): `npm run dev` → `scripts/dev.mjs`, `npm run setup` → `scripts/setup.mjs` (pip install for the backend, `npm install` in `frontend/`); only dependency is `tree-kill`
- [x] `npm run dev` starts only the backend and frontend, with preflight checks and one-line fixes (Python, `backend/.env`, `frontend/node_modules`, ports free → PID + `taskkill` command), coloured `[backend]` / `[frontend]` log prefixes, waits for backend `/docs`, and kills both process trees on Ctrl+C / terminal close / either process exiting
- [x] Machine-specific settings in an optional gitignored root `.env.dev` (`PYTHON`, `BACKEND_PORT`, `FRONTEND_PORT`, `OLLAMA_URL`), documented in `.env.dev.example`
- [x] Ollama is never started or stopped by the script (DEC-31); it only warns when Ollama is unreachable. Each developer's model location stays in their own `OLLAMA_MODELS`
- [x] `frontend/next.config.ts` pins `turbopack.root` / `outputFileTracingRoot` to `frontend/` so the root `package.json` can't trigger the "React Client Manifest" error
- **Files:** `package.json`, `package-lock.json`, `scripts/dev.mjs`, `scripts/setup.mjs`, `scripts/env.mjs`, `.env.dev.example`, `.gitignore`, `frontend/next.config.ts`, `README.md`
- Done when: dev stack can be launched reliably with a single command.

### Quick fixes (before Phase 0)

**QF-1 Assessments not saving (NEW-01)** · Critical · S · Owner: Nidhi · Status: DONE (2026-10-10)
- [x] Check the browser Network tab for the create-assessment request (missing request vs error response)
- [x] `git show 0625d04 -- <AddAssessmentModal path>` to see what the conflict resolution removed
- [x] Restore the API call and its error handling; confirm the row appears in `assessments` and survives a refresh
- Done when: a created assessment is in the database and appears after reload.

**QF-2 Class page shows real data (NEW-02, NEW-03)** · High · S · Owner: Nidhi · Status: DONE (2026-10-11)
- [x] Title and breadcrumb use the class `name` (and course name) from the API, not the URL
- [x] "Total Students" comes from the API (0 / empty state when no roster or marks exist) or is hidden until T3.1
- Done when: no UUID or invented number is visible on the class page.

**QF-3 Class-creation banner and loading screen (UX-01, UX-02)** · Medium · S · Owner: Nidhi · Status: DONE (merged into T0.8)
- [x] While the CP is being extracted, show a persistent banner: creating a class takes a few minutes, keep this page open
- [x] Warn on tab close / navigation during extraction (`beforeunload`)
- [x] A proper loading screen: branded, with the expected steps (reading PDF → course details → COs → POs → mapping → assessment scheme) and elapsed time
- Note: real step-by-step progress needs background jobs (T1.3); until then show the steps as an animated sequence, not fake percentages.
- Done when: a user can't miss that extraction is running and roughly how long it takes.

**QF-4 Faster CP extraction (NEW-06, NEW-07)** · High · M · Owner: Manav · Status: TODO
Details and progress: docs/manav-backlog.md

**QF-5 CO-PO mapping accuracy (NEW-04, NEW-05)** · High · S · Owner: Manav · Status: TODO
Details and progress: docs/manav-backlog.md

### Phase 0 — Stabilize (today's flow gives correct numbers or fails loudly)

**T0.2 Non-blocking extraction; Ollama optional at startup** · Critical · S · Owner: Manav · Status: DONE (2026-10-12) — covered by T0.2a and T1.3

*T0.2a (the Ollama part: no startup check, never launch `ollama serve`, `/health/llm`, 503 from extraction endpoints) was done by Nidhi on 2026-10-12 and fixes B-19. The rest (B-16) was covered by T1.3 on 2026-10-12: the upload handlers only queue a job, the worker holds no DB session during LLM calls, and one worker runs one job — so one LLM call — at a time.*

Details and progress: docs/manav-backlog.md

**T0.3 Error handling and API contract** · Critical · M · Owner: TBD · Status: DONE (2026-10-11)

*Fixes B-07, B-17, B-18, B-22, S-06.*
- [x] Decimals as JSON numbers (fixes NaN%, B-07): `Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]`
- [x] Re-raise `ServiceError` before catch-alls; no raw exception text to users
- [x] Middleware so 500s keep CORS headers (add HTTP middleware inside CORS)
- [x] One error format for all errors (both `HTTPException` and request-validation errors)
- [x] PATCH changes only sent fields; `null` clears
- [x] `Literal` statuses/types; `Field` validations (ge=0, max_length)
- [ ] Frontend types generated from OpenAPI (`openapi-typescript`)
- **Files:** `schemas/*`, `routes/*`, `main.py`, `frontend/services/*`
- **Risks:** stricter checks could reject existing data; apply to request schemas only.
- [x] Tests: OpenAPI check that no numeric field is typed as string; error format and CORS headers on 404/409/422/500; CP upload to missing class returns 404

**T0.1 Reproducible environment** · High · S · Owner: TBD · Status: DONE (2026-10-11)

*Fixes B-23, B-10 (partially).*
- [x] Pin `requirements.txt` + `requirements-dev.txt`; add `requests`; choose pandas 2 vs 3 (test with T0.5 workbooks)
- [x] Reject `.xls` with a clear message (unless D-15 says otherwise)
- [x] Root README with setup steps (incl. `python -m alembic`, `python -m uvicorn main:app --reload --port 8000` on Windows); `.python-version`
- **Files:** `backend/requirements*.txt`, `README.md`, `routes/marks.py`
- **Risks:** pandas 2 vs 3 changes how marks are parsed; run T0.5 test workbooks on both before choosing.
- Done when: a fresh clone can install, migrate and start using only the README.

**T0.5 Stop marks import losing data** · Critical · M · Owner: TBD · Status: DONE (2026-10-11)

*Fixes B-01, B-02, B-05, B-06, B-09, B-10.*
- [x] New sub-part header detection: treat a row as header only if student-ID cell is empty *and* at least half the question columns hold sub-part labels (B-01)
- [x] Skip and report ID-less rows ("Row 3 skipped: no student ID"); reject only rows that have marks but no ID (B-02)
- [x] Recognize the "Max Marks" row and check it against each question's `max_marks`
- [x] 0 ≤ mark ≤ max check with cell references (B-09)
- [x] "nan" names → empty (B-10)
- [x] One shared question-ID normalizer: "1(a)", "Q.1", "Q1(a)", "2(a)" all match (B-05)
- [x] Keep whole-question total columns (B-06)
- [x] One test workbook per bug
- **Files:** `modules/marks/marks_extractor.py`, `marks_parser.py`, `marks_normalizer.py`, `marks_validator.py`, `services/marks_upload_service.py`, `modules/attainment/attainment_service.py`
- **Risks:** still guesswork about layout; stopgap until Phase 3 template becomes the supported path.
- Done when: every test workbook imports correctly or fails with a message naming the cell.

**T0.4 One question set per assessment** · Critical · M · Owner: Antigravity · Status: DONE (2026-10-11)

*Fixes B-03, B-04. Depends: T0.3.*
- [x] Second QP upload → 409 when questions already exist
- [x] `DELETE /assessments/{id}/questions`, blocked (with a clear reason) when marks or calculations use them
- [x] Workspace uploads the QP once, shows saved questions, has "Replace question paper"
- [x] Migration: remove duplicates safely (D-17), then `UNIQUE(assessment_id, question_no)`
- [x] Check T0.5's B-06 fix (it creates a parent Question row for whole-question marks columns) doesn't duplicate questions or double-count marks
- **Files:** `services/question_service.py`, `routes/questions.py`, new Alembic revision, the workspace page
- **Risks:** Supabase may already hold duplicate sets that marks refer to; migration must keep the referenced set and report conflicts, never delete blindly.
- Done when: the database makes duplicate question numbers within an assessment impossible.

**T0.9 Lock down legacy endpoints and API key** · High · S · Owner: TBD · Status: DONE (2026-10-11)

*Fixes S-02, S-03.*
- [x] Legacy routes behind `ENABLE_LEGACY_ROUTES` (default off) or deleted (D-16)
- [x] `hmac.compare_digest` for the API key; document that `NEXT_PUBLIC_*` is public
- **Files:** `main.py`, `.env.example`
- Done when: no unauthenticated route triggers LLM work or serves report files.

**T0.13 Atomic Course Policy replace and wipe class data** · High · M · Owner: Antigravity · Status: DONE (2026-10-11)

*Enforces: a class has exactly one course policy. Uploading a new CP replaces it and wipes all dependent class data.*
- [x] Run full extraction of new file FIRST; if extraction fails, change nothing and return the error
- [x] On extraction success, in ONE transaction delete: reports (DB rows + files in `REPORTS_DIR`), calculations and results, marks uploads and student marks, students of the class, questions and question-CO mappings, assessments, old course policy with its COs/POs/PSOs/mappings/documents; then save new CP. Roll back everything if any step fails
- [x] `GET /api/v1/classes/{id}/course-policy/replace-impact` returns counts `{assessments, questions, marks_uploads, student_marks, students, calculations, reports}`
- [x] Removed CP versioning from T0.8 (version history list, "is_active", delete-old-version endpoint); kept class two-step wizard and draft logic unchanged
- [x] UI `CoursePolicyPanel.tsx`: renamed "Upload New Version" to "Replace course policy", removed version history list; warning modal with impact counts and class name typing confirmation before upload; sequential animated progress screen with beforeunload guard; refreshes class data so assessment list and charts clear
- [x] Tests: `backend/tests/test_t13_replace_cp.py` verifying impact counts, atomic wipe and replace, and data intact on failed extraction
- **Files:** `services/course_policy_service.py`, `routes/course_policies.py`, `schemas/class_.py`, `frontend/services/classes.ts`, `CoursePolicyPanel.tsx`, `DataProvider.tsx`, `test_t13_replace_cp.py`
- Done when: replacing a CP atomically wipes all class data only after a successful extraction and confirmed warning modal.

**T0.10 Test harness and CI** · High · M · Owner: Agent · Status: DONE (2026-10-11)

*Depends: T0.1.*
- [x] `backend/tests/` with pytest, transactional rollback fixture (`db_session` with connection + savepoint rollback leaving 0 rows), data factories (`make_course`, `make_class`, `make_assessment`, `make_questions`), fake LLM provider (`FakeLLMProvider`)
- [x] Recorded LLM responses for sample documents (`backend/tests/fixtures/synthetic_cp_response.json`, `synthetic_qp_response.json`)
- [x] GitHub Actions: `.github/workflows/ci.yml` running postgres:16 service, pytest, `alembic upgrade head` + `alembic check`, `tsc`, ESLint (continue-on-error due to 4 pre-existing errors), `next build`, conflict-marker check outside prompts
- [x] Regression tests for B-01…B-10
- [x] Safe data reset utility: `backend/scripts/reset_data.py` (TRUNCATE ... RESTART IDENTITY CASCADE except `alembic_version`, requires typing "RESET", purges `REPORTS_DIR`)
- **Files:** `backend/tests/conftest.py`, `backend/tests/fixtures/*`, `backend/tests/test_t10_harness.py`, `backend/scripts/reset_data.py`, `.github/workflows/ci.yml`
- **Risks:** sample PDFs/sheets may contain real student data (gitignored); keep test fixtures synthetic or redacted.
- Done when: CI blocks merges on failure and includes regression tests for B-01 to B-10.

**T0.6 Correct reports** · High · M · Owner: TBD · Status: DONE (2026-10-11)

*Fixes B-08, B-14, B-15. Depends: T0.3.*
- [x] Build reports from saved DB rows via a `ReportContext` object (not raw AI output); fix key names (B-08 blank Mapping sheet)
- [x] One row per question listing all its COs (B-14)
- [x] Absolute output directory; Download reuses the existing report (B-15)
- [x] Check that the chosen `course_policy_id` belongs to the calculation's class
- **Files:** `services/report_service.py`, `modules/report/report_generator.py`, `routes/reports.py`, `DownloadSection.tsx`
- **Risks:** the exact NBA layout isn't documented because the template file is missing (D-12).
- Done when: the Mapping sheet matches the CP exactly for a test policy.

**T0.7 Stop showing fake data** · High · M · Owner: Antigravity · Status: DONE (2026-10-11)

*Fixes B-26, B-27. Depends: T0.3, T0.4.*
- [x] Frontend uses the real API
- [x] Empty state on class CO/PO charts instead of hardcoded bars
- [x] Remove the mock Quiz "Map Questions" dialog; show real questions and CO tags read-only
- [x] Load latest calculation and questions on page open (results survive refresh)
- [x] Show QP/marks validation warnings; real student count; CP version + status; no invented max marks
- **Files:** `ChartsSection.tsx`, `QuizAssessmentTemplate.tsx`, `QuestionMappingModal.tsx`, workspace page, `StatisticsSection.tsx`
- Done when: every number on screen comes from the API, and refreshing keeps the results.

**T0.8 Class, CP and delete lifecycle** · High · M · Owner: TBD · Status: DONE (2026-10-11)

*Fixes B-20, B-21, UX-01, UX-02; absorbs QF-3. Depends: T0.3.*
- [x] Two-step "Add class" wizard: details then CP upload; class starts as 'draft' and activates upon successful CP extraction (fixes B-20)
- [x] Loading screen with animated sequential steps, elapsed timer, beforeunload/navigation guard, retry/discard (fixes UX-01, UX-02; absorbs QF-3)
- [x] Course Policy panel on the class page: active CP, upload new version, version history (fixes B-20)
- [x] Delete for unused CPs, calculations, reports; 409 naming blockers; archive/unarchive for classes and assessments with data (confirm by typing name) (fixes B-21)
- [x] Migration revision `c0e8a71d2b34`: `classes.setup_status`, `classes.archived_at`, `assessments.archived_at`; shared query helper hides draft and archived classes by default
- **Files:** `AddClassModal.tsx`, `CoursePolicyPanel.tsx`, `DeleteConfirmationModal.tsx`, `DataProvider.tsx`, `class_service.py`, `course_policy_service.py`, `assessment_service.py`, `report_service.py`, `attainment_calc_service.py`, `c0e8a71d2b34_add_setup_status_and_archived_at.py`
- Done when: any mistaken upload can be removed or replaced from the UI.

**T0.12 Auto-create assessment cards from the CP (FEAT-01)** · Medium · M · Owner: Agent · Status: DONE (2026-10-11) · Depends: T0.8, QF-1
- [x] After CP extraction, create one assessment per scheme component (name, type, max marks, scaled marks if any) as editable cards, in the same transaction as the CP save; status `CREATED`, `source = "course_policy"`
- [ ] Store the CP's assessment→CO table (e.g. MPMC §4.4) on each card for later use (D-6) → *not done here: the CP pipeline doesn't extract this table yet; moved to the Marks & Attainment track (D-6 / T4.1)*
- [x] Don't create duplicates when the CP is re-uploaded (a replace wipes the old cards and recreates them; the endpoint skips names that already exist); show which cards came from the CP ("From course policy" badge)
- [x] Teacher can edit or delete any auto-created card
- [x] Empty or unreadable scheme: nothing is created and a warning is returned ("No assessment scheme found in the course policy — add assessments manually")
- [x] `POST /classes/{id}/assessments/from-course-policy` creates the cards for existing classes; class page shows "Create assessments from course policy" while the class has none of them
- [x] CP extraction success screen (Add Class wizard and Replace course policy) lists the cards that were created
- [x] Tests: `backend/tests/test_t12_auto_assessments.py`
- **No migration:** the source flag, scaled marks and note are recorded on the policy (`course_policies.raw_extraction["auto_assessments"]`, keyed by assessment id) and exposed as read-only fields on `AssessmentRead`.
- **Files:** `modules/cp/assessment_scheme.py`, `services/assessment_service.py`, `services/course_policy_service.py`, `routes/assessments.py`, `routes/course_policies.py`, `schemas/assessment.py`, `schemas/course_policy.py`, `AssessmentCard.tsx`, `AssessmentGrid.tsx`, `CreatedAssessmentsList.tsx`, `AddClassModal.tsx`, `CoursePolicyPanel.tsx`, `DataProvider.tsx`
- Done when: uploading the MPMC CP produces Class Test 1 (10), Class Test 2 (10), Project (15), Lab (10), Lab Exam + Viva (5) and TEE (100 → 50) cards. *(Checked against the synthetic fixture and the saved `cp_ai_output.json` scheme; the MPMC PDF itself still needs a live run in H-2.)*

**T0.11 Repo hygiene** · Low · S · Owner: Antigravity · Status: DONE (2026-10-11)

*Fixes B-28. Depends: T0.10.*
- [x] Remove committed generated files (`backend/output/Attainment_Report.xlsx`, `frontend/tsconfig.tsbuildinfo`); add generated paths (`backend/output/`, `*.tsbuildinfo`, `frontend/next-env.d.ts`) to `.gitignore`
- [x] Delete unused `shared/*` helpers (`excel_utils.py`, `text_normalizer.py`); delete unused/broken `_resolve_question_hierarchy` and its tests; comment `generate_nba_workbook` as unused until T4.4
- [ ] Merge the two `llm_client.py` copies (URL, model, context configurable) → *(moved to Manav T0.11b)*
- [x] `print` → logging (`logging.getLogger(__name__)`, never logging document text or student data); fix 4 ESLint `react-hooks/set-state-in-effect` errors (`CourseModal`, `StatCard`, `CustomDatePicker`, `useGreeting`); remove `continue-on-error` from CI workflow
- Done when: lint is clean and no unused modules remain.

**UX-03 Assessment modals and strict workspace upload order** · Medium · S · Owner: Nidhi · Status: DONE (2026-10-11)
- [x] Add/Edit Assessment modals get the Add Class wizard treatment: max-height 90vh, fixed header and footer, only the body scrolls, full-viewport backdrop (shared `FormModal`)
- [x] Date picker and dropdowns render in a portal with fixed positioning and flip upward when there is no room below, so a modal never clips them (shared `CustomSelect`, `CustomDatePicker`, `useFloatingPanel`)
- [x] Workspace upload flow in strict order: Question Paper ("Extract questions") → Student Marks locked with "Extract questions first" until questions are saved, then "Extract marks" → "Generate Attainment" appears only after marks are saved
- [x] A selected-but-unextracted file is labelled "Not extracted yet"; after extraction the card shows the saved state (question count / student count) with "Replace"
- [x] Downloads & Reports: "Regenerate Report" button removed; only "Download Attainment Report" remains (backend reuses or creates the report); frontend `regenerate` argument removed (backend flag untouched)
- **Files:** `components/shared/FormModal.tsx`, `hooks/useFloatingPanel.ts`, `CustomSelect.tsx`, `CustomDatePicker.tsx`, `FileUpload.tsx`, `AddAssessmentModal.tsx`, `EditAssessmentModal.tsx`, `UploadSection.tsx`, `DownloadSection.tsx`, `services/reports.ts`, the workspace page
- Done when: nothing in the assessment modals is clipped and the workspace cannot be used out of order.

**T0.14 Cascading deletes; archiving removed** · High · M · Owner: Agent · Status: DONE (2026-10-11)

*Rule (DEC-32): Course → Class → (Course Policy, Assessments → Questions → Marks → Attainment → Reports). Deleting anything deletes everything under it, in ONE transaction, including report files on disk. No archiving. Supersedes the 409 "has data — archive it instead" behaviour of T0.8 (B-21).*
- [x] `services/cascade_delete.py`: `delete_assessment_tree`, `delete_class_tree`, `delete_course_tree`, reusing the T0.4 / T0.13 wipe helpers. Class tree = course policy + COs/POs/PSOs/CO-PO mappings + document rows, assessments (via `delete_assessment_tree`), students and everything referencing them. Course tree = all its classes, drafts included
- [x] `DELETE /courses/{id}`, `/classes/{id}`, `/assessments/{id}` use them (no more 409); any error rolls the whole delete back
- [x] `GET /courses/{id}/delete-impact`, `/classes/{id}/delete-impact`, `/assessments/{id}/delete-impact` return counts of everything that will be deleted
- [x] Archiving removed: archive/unarchive endpoints, service functions, UI paths and the `archived_at` filters and fields
- [x] Migration `f3a9c4d7b215` (revision file only — **not run**): deletes already-archived classes/assessments with their trees and report files, then drops `classes.archived_at` and `assessments.archived_at`
- [x] Frontend: one shared confirm modal for every delete (course, class, assessment) showing the delete-impact counts and requiring the typed name; on failure the item stays and the error is shown
- [x] Stats come from the backend: `CourseRead.class_count` / `draft_class_count` / `student_count` and `GET /dashboard/stats` (active classes only; drafts listed under "Setup incomplete"), refetched after every create/delete; client-computed counts removed
- [x] Tests: `backend/tests/test_t14_cascade.py` (every table checked for course / class / assessment delete, impact counts, mid-way failure rolls back, backend counts)
- **Files:** `services/cascade_delete.py`, `services/stats_service.py`, `routes/dashboard.py`, `routes/courses.py`, `routes/classes.py`, `routes/assessments.py`, `services/*_service.py`, `models/course.py`, `models/assessment.py`, `schemas/*`, migration `f3a9c4d7b215`, `DeleteConfirmationModal.tsx`, `DataProvider.tsx`, `services/deleteImpact.ts`, `services/dashboard.ts`, dashboard / course / class pages
- **Risks:** deletes are permanent and there is no undo; a rolled-back delete may already have removed report files from disk (they are regenerated on the next download).
- Done when: deleting a course, class or assessment from the UI removes it and everything under it, and every count on screen matches the database.

**T0.15 Abbreviations, display choice and derived fields** · Medium · M · Owner: Agent · Status: DONE (2026-10-11)

*Decision: DEC-33.*
- [x] Course: `name` = full name, `abbreviation` required (max 15), new `display_name` ('full' | 'abbreviation', default 'full'). Class: `class_name` = full name, new required `abbreviation` and `display_name`
- [x] Create/Edit Course modal and Add Class wizard step 1 / Edit Class: "Full name", "Abbreviation" and a radio group "Show on cards: Full name / Abbreviation"
- [x] Cards, page titles and breadcrumbs show the chosen name, with the other as subtitle/tooltip; search matches both
- [x] `courses.program` removed (model, schemas, frontend); the report's "Program Name" uses the course policy's program, else the course's department
- [x] `classes.year_of_study` derived from semester on create/update (1–2 → 1, 3–4 → 2, 5–6 → 3, 7–8 → 4); no longer accepted from the client
- [x] Assessments created from the course policy (T0.12) are dated with the day the CP extraction finished
- [x] Migration `a7d2e5b91c40` (revision file only — **not run**): adds `courses.display_name`, `classes.abbreviation`, `classes.display_name`; backfills abbreviations (course: existing value or name cut to 15; class: division + semester, e.g. "A-S3"); drops `courses.program`; backfills `year_of_study` from semester and the date of CP-sourced assessments that have none
- [x] Tests: `backend/tests/test_t15_fields.py`; factories and affected tests updated; DB tests now stop with a clear message when the database is behind the newest migration
- **Files:** `models/course.py`, `schemas/common.py`, `schemas/course.py`, `schemas/class_.py`, `services/course_service.py`, `services/class_service.py`, `services/assessment_service.py`, `services/report_service.py`, migration `a7d2e5b91c40`, `tests/conftest.py`, `lib/displayName.ts`, `DisplayNameChoice.tsx`, `CourseModal.tsx`, `AddClassModal.tsx`, `CourseCard.tsx`, `ClassCard.tsx`, `DataProvider.tsx`, `useSearch.ts`, `useClassFilters.ts`, dashboard / course / class / workspace pages
- **Risks:** the backend cannot read courses or classes until the migration is applied (`python -m alembic upgrade head`); dropping `courses.program` cannot be undone.
- Done when: every course and class has both names and shows the one the teacher picked.

**UX-04 Readable URLs and the modal close button** · Medium · M · Owner: Agent · Status: DONE (2026-10-12)

*Decision: DEC-34.*
- [x] `slug` column on courses, classes and assessments: lowercase, hyphenated, from the abbreviation (fallback: name; assessments use the name), e.g. `/dm/btech-aids-a/mt-1`. Unique per parent (courses globally, classes within the course, assessments within the class), "-2", "-3" on clashes; regenerated when the abbreviation/name changes
- [x] Slugs are assigned in one place — a session `before_flush` hook in `models/slugs.py` — so every create and rename path gets one
- [x] Migration `b4e8f1a6d372` (revision file only — **not run**): adds the columns, backfills slugs for existing rows (oldest row keeps the plain slug), adds the unique constraints
- [x] Lookups by slug: `GET /courses/by-slug/{slug}`, `GET /courses/{course_id}/classes/by-slug/{slug}`, `GET /classes/{class_id}/assessments/by-slug/{slug}`; everything else keeps using ids
- [x] Frontend: every link and router push is built from slugs (`lib/routes.ts`); pages resolve slug → record with `useRouteRecords` (loaded data first, the by-slug endpoints decide for an unknown slug); unknown slug → shared "not found" state; a rename replaces the URL with the new slug; no route or link builds a URL from an id (checked with grep)
- [x] Close (×) button (`ModalCloseButton`, used by every modal and wizard): circular background always visible and unchanged on hover; only the × rotates 90° on hover and back, 400 ms ease; no motion under `prefers-reduced-motion`. The shared `Modal` now shows it even without a title bar
- [x] Tests: `backend/tests/test_ux04_slugs.py`
- **Files:** `models/slugs.py`, `models/course.py`, `models/assessment.py`, `schemas/*`, `services/course_service.py`, `services/class_service.py`, `services/assessment_service.py`, `routes/courses.py`, `routes/classes.py`, `routes/assessments.py`, migration `b4e8f1a6d372`, `lib/routes.ts`, `hooks/useRouteRecords.ts`, `NotFoundState.tsx`, `ModalCloseButton.tsx`, `Modal.tsx`, `DataProvider.tsx`, cards, `AddClassModal.tsx`, dashboard / course / class / workspace pages
- **Risks:** the backend cannot read courses, classes or assessments until the migration is applied; old UUID links and bookmarks stop working; a rename changes the URL, so a link shared before the rename shows "not found".
- Done when: the address bar never shows a UUID.

### Phase 1 — Foundations

**T1.1 Login and ownership (+ FEAT-02)** · Critical · L · Depends: D-1, D-2 · Status: DONE (2026-10-12)

*Fixes S-01, S-02, S-10. Decisions: DEC-36 (D-1), DEC-37 (D-2). How it works: setup-and-architecture.md §2.8.*

**Design (as built):** Supabase Auth with email + password. FastAPI verifies the access token (signature, expiry, issuer, audience `authenticated`) against the project's JWKS in a `current_user` dependency; the legacy shared secret (HS256) is accepted only when `SUPABASE_JWT_SECRET` is set. Two roles: ADMIN (sees and changes everything) and FACULTY (only the courses they own and everything under them). Ownership is a single `courses.owner_id`. Every service function receives the acting user and checks their scope; anything outside it is a 404, so ids and slugs can't be probed. The frontend holds only the public anon key.

- [x] Supabase Auth; FastAPI verifies the JWT (JWKS) in a `current_user` dependency (`backend/auth/`); no or invalid token → 401
- [x] `users` table with roles ADMIN / FACULTY (created on a person's first authenticated request, FACULTY by default); `courses.owner_id`; course code and slug unique per owner
- [x] Every service checks the acting user's scope (`services/access.py`); out of scope → 404
- [x] Every `/api/v1` route behind `current_user`; `/health/db` and `/health/llm` public; `GET /api/v1/me`
- [x] Login page (`/login`), route guard (`AuthProvider` in the teacher layout), real name / email / role and a working Sign out; cached data dropped on sign-out; API key removed
- [x] Row Level Security enabled on every table (migration `d5c2a8f4e961`), because the anon key is now in the browser
- [x] Dev-only seed script `backend/scripts/seed_users.py` with 5 users (one dev password from `DEV_SEED_PASSWORD`, never hardcoded; refuses to run when `ENV=production`); gives ownerless courses to Admin User:

| Name | Email | Role |
|---|---|---|
| Admin User | admin@attainx.test | ADMIN |
| Priya Sharma | priya@attainx.test | FACULTY |
| Rahul Mehta | rahul.faculty@attainx.test | FACULTY |
| Ananya Iyer | ananya.faculty@attainx.test | FACULTY |
| Karan Desai | karan.faculty@attainx.test | FACULTY |

- **Files:** new `backend/auth/`, `models/user.py`, `services/access.py`, `routes/me.py`, `scripts/seed_users.py`, all routes and services; frontend `lib/supabase.ts`, `services/session.ts`, `services/me.ts`, `components/providers/AuthProvider.tsx`, `app/login/`, `apiClient.ts`, `Navbar.tsx`, `AccountPanel.tsx`
- [x] Tests: `backend/tests/test_t11_auth.py` — every `/api/v1` route × {no token, garbage token, old API key} → 401; every way into another teacher's course tree → 404; owner and admin → 200; token checks (expiry, audience, issuer, signature, algorithm)
- **Known limit:** an ADMIN sees every owner's courses, and two owners may use the same course slug. The URL `/<slug>` then opens the admin's own course, else the oldest one. Fix later with an owner-qualified admin URL if it comes up.
- Done when: anonymous requests get 401 and out-of-scope requests get 404. ✔

**T1.2 Review status + provenance** · Critical · M · Depends: T0.4, T0.10 · Status: DONE (2026-10-12)

*Fixes NEW-09. Decisions: DEC-27, DEC-28 (no versioning: replacing deletes old data), DEC-37 (teachers approve their own CP/QP), DEC-39 (badges). How it works: database.md §2.2, parsing.md §2.6, courses-and-classes.md §2.2, assessments.md §2.3.*

**Design (as built):** reduced scope — review status and provenance only, no versioning and no `edited_by` / `edited_at` (those arrive with the edit APIs in T2.1).

- [x] Review status: `course_policies.review_status` and `assessments.qp_review_status` (`DRAFT` | `APPROVED`, CHECK-constrained, default `DRAFT`), with `reviewed_by` / `qp_reviewed_by` (FK → users, SET NULL) and `reviewed_at` / `qp_reviewed_at`. A new or replaced CP/QP starts as DRAFT; deleting an assessment's questions also resets it.
- [x] Endpoints: `POST /course-policies/{id}/approve` and `/reopen`; `POST /assessments/{id}/questions/approve` and `/reopen`. Owner or admin; anyone else gets 404. Approving a question paper that does not exist is a 409. **No gating yet** — Generate still works on a DRAFT (T2.4).
- [x] Provenance: nullable JSONB `provenance` on `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, `co_po_mappings`, `questions`: `{"method": "llm"|"regex"|"table"|"manual", "page", "source_text" (≤ 500 chars), "original_value"}`. Stored only — no API response includes it and the UI never shows it. The method is the one actually used at save time (`services/provenance.py`): mapping cells read from the CO-PO table → `table` (with the table's page and the cell as written, e.g. "H"); POs / PSOs found by the regex → `regex`; everything else → `llm`. `page` / `source_text` are null where unknown.
- [x] Error honesty (NEW-09): `OperationalError` / `DBAPIError` during a CP or QP upload → 503 `DatabaseUnavailableError` "Database unavailable, please try again", not the extraction-failed message.
- [x] Migration `e7b3d9c1a4f2` (applied 2026-10-12).
- [x] UI: verification badge and "Mark as verified" / "Reopen" on the Course Policy panel and the Question Paper card (UX-07).
- **Files:** `models/course_policy.py`, `models/assessment.py`, `services/provenance.py` (new), `services/course_policy_service.py`, `services/question_service.py`, `services/errors.py`, `routes/course_policies.py`, `routes/questions.py`, `schemas/`, `main.py`, `alembic/versions/e7b3d9c1a4f2_review_status_and_provenance.py`
- [x] Tests: `backend/tests/test_t12_review.py` — new CP/QP are DRAFT; approve / reopen set and clear the reviewer; replace resets to DRAFT; other faculty 404, anonymous 401, admin allowed; provenance for mapping cells (table), POs (regex), fallbacks (llm) and questions; provenance never in a response; DB error during CP / QP upload → 503 with the database message; a real extraction error is still 502.
- **Known limit:** the extraction modules do not report which step produced a value or where in the PDF it was, so `services/provenance.py` re-runs the cheap deterministic helpers (PDF text/tables, PO regex, table reader) on the same file to work out the method. Per-field `page` / `source_text` from the extraction itself is on Manav's backlog.
- Done when: every CP and question set is DRAFT or APPROVED, and each extracted row records how it was extracted. ✔

**UX-07 Profile page, Help/FAQ page, lucide-only icons, verification badges, colour tokens** · Low · M · Owner: Agent · Status: DONE (2026-10-12)

*Decision: DEC-39. How it works: setup-and-architecture.md §2.8 (Frontend).*

- [x] Verification badge (`components/shared/VerificationBadge.tsx`) on the Course Policy panel and the Question Paper card: Verified → lucide `BadgeCheck`, `#216E39` on `#E6F4EA`, "Verified · <name>, <date>"; Not verified → lucide `BadgeAlert`, `#4B5563` on `#F3F4F6`. Buttons "Mark as verified" / "Reopen". "Active" badge uses `#172B4D`.
- [x] Colours: the brand red is the `--color-primary` token, now `#C8102E`; every hard-coded `#890000` (and the navbar / footer / login gradient reds) was replaced by the token (the gradient ends are derived from it with `color-mix`). Stats / info cards use `--color-card-dark` `#334155`. Error-state reds (Tailwind `red-*` in alerts) are not the brand colour and were left alone.
- [x] "From course policy" badge removed from assessment cards.
- [x] Profile is a page: the profile icon opens `/profile` (name, email, role, member since; Change password via Supabase `updateUser` with a confirm field; Sign out with a confirm dialog; back arrow and breadcrumb). `GET /api/v1/me` gained `created_at`. The old account modal (`AccountPanel.tsx`) is deleted.
- [x] Help page `/help`, linked from the profile page: searchable FAQ accordion (`constants/faq.ts`), back arrow and breadcrumb.
- [x] `profile` and `help` added to the reserved course slugs (`models/slugs.py`) so a course can never shadow the new pages.
- [x] Icons: lucide-react only; the logo (`components/icons/index.tsx`) is the one inline `<svg>`.
- Done when: 0 inline `<svg>` besides the logo, 0 old red hex values, `tsc` / ESLint / `next build` clean. ✔

**T1.3 Background extraction jobs** · High · L · Depends: T0.2 · Status: DONE (2026-10-12)

*Decision: DEC-40 (and DEC-18). How it works: setup-and-architecture.md §2.9, parsing.md §2.3, database.md §2.2 (`jobs`). Covers the rest of T0.2 (B-16).*

- [x] `jobs` table (migration `a9c4e2f7b618`): kind (`cp_extract` | `qp_extract`), status (`queued` | `running` | `succeeded` | `failed`), owner, target ids, replace flag, temp file path, original filename, step / step_index / steps_total, user-safe error, JSONB result, attempts, heartbeat and timestamps. Partial unique indexes allow one queued/running job per class (CP) and per assessment (QP).
- [x] Uploads are jobs: `POST /classes/{id}/course-policy` and `POST /assessments/{id}/questions` (first upload and replace) check the request (exists and owned, PDF, 20 MB, the QP rules, Ollama reachable → else 503 as before), save the file to `JOB_TMP_DIR` (default `backend/tmp_jobs`, gitignored), insert a queued job and answer `202 {job_id}`. A second upload for the same class / assessment while one is queued or running → 409.
- [x] Worker `python -m worker` (`backend/worker/`): claims the oldest queued job with `SELECT … FOR UPDATE SKIP LOCKED`, runs one job at a time, writes step + heartbeat while running (heartbeat thread every 30 s), holds no DB session during LLM calls, saves with the existing persist / replace code in one transaction together with the job's result, deletes the temp file, marks the job succeeded / failed. A failed job leaves no partial data.
- [x] Stale jobs (no heartbeat for 10 minutes) are re-queued once, then failed. This replaces the "retries with backoff" first planned: a failed extraction is not retried automatically, the teacher presses Retry.
- [x] Steps reported — CP: Reading PDF, Course details, Course outcomes, Program outcomes, CO-PO mapping, Assessment scheme, Saving. QP: Reading PDF, Questions, CO tags, Saving. `modules/cp` and `modules/qp` gained only an optional `progress` callback (default `None`); extraction logic is unchanged.
- [x] `GET /jobs/{id}` (uploader, owner of the class, admin; anyone else 404) → status, step, step_index, steps_total, steps, error, result, elapsed_seconds. `GET /classes/{id}/jobs/active` and `GET /assessments/{id}/jobs/active` → the queued/running job or `null`.
- [x] `npm run dev` starts the worker as a third process with a `[worker]` log prefix and stops it with the others.
- [x] Frontend: `useJob(jobId)` polls every 2 s until the job finishes. The class wizard step 2, CP replace, QP extract and QP replace show the job's real steps (done ✓ / running spinner / pending) and the elapsed time; the "don't close this tab" guard is gone and the screen says "You can leave this page — extraction continues in the background." Pages re-attach to an active job on load; draft classes with a running job show "Extracting…" in the Setup incomplete list; a failed job shows its error with Retry.
- [ ] `ExtractionProvider` interface that records which model and prompt version ran — not part of this task; still open (the extraction modules are Manav's area).
- **Files:** `backend/worker/` (new), `models/job.py` (new), `schemas/job.py` (new), `services/job_service.py` (new), `routes/jobs.py` (new), `routes/course_policies.py`, `routes/questions.py`, `services/course_policy_service.py`, `services/question_service.py`, `modules/cp/cp_service.py`, `modules/cp/cp_parser_ai.py`, `modules/qp/qp_service.py`, `modules/qp/qp_parser_ai.py`, `alembic/versions/a9c4e2f7b618_jobs.py`, `scripts/dev.mjs`; frontend `hooks/useJob.ts` (new), `hooks/useClassPolicyJob.ts` (new), `services/jobs.ts` (new), `components/shared/ExtractionStatus.tsx`, `components/providers/DataProvider.tsx`, `components/classes/AddClassModal.tsx`, `components/class-dashboard/CoursePolicyPanel.tsx`, `components/assessment-workspace/UploadSection.tsx`, `app/(teacher)/[courseSlug]/page.tsx`
- [x] Tests: `backend/tests/test_t13_jobs.py` (fake LLM; the worker's loop function is called directly, never as a process) — upload returns 202 and creates a queued job; the worker runs it to succeeded with the right result and data saved; a failed extraction or a failure halfway through saving → failed job, nothing saved, temp file removed; second job for the same class / assessment → 409; stale job re-queued once, then failed; other faculty cannot read the job (404). The older upload tests now run the worker too.
- **Known limits:** one worker on one machine; the backend and the worker must share `JOB_TMP_DIR`. Uploads stay "Queued" while the worker is not running. A job that failed while nobody was watching is shown on return only within the same browser session (the `/jobs/active` endpoints return queued/running jobs only). Marks uploads are not jobs.
- Done when: uploads return in under a second and the UI shows live progress. ✔ (not checked in a browser by the agent)

**T1.4 Source file storage** · High · M · Depends: T1.1 · Status: DROPPED (2026-10-12): replace deletes old data, so originals aren't kept; jobs use a temp folder

*Decision: DEC-41. The uploaded PDF lives in `JOB_TMP_DIR` only until its job finishes (T1.3) and is then deleted; `documents` keeps the file name, size and SHA-256 only. T2.2's "PDF beside editable tabs" and T4.4 listed this task as a dependency: they need their own answer for where the PDF comes from when they are planned.*

- ~~Private Supabase bucket; `documents.storage_path` and `uploaded_by` always set~~
- ~~Signed-URL endpoint for the PDF viewer~~
- ~~Warning when an identical file (SHA-256) was already uploaded~~
- ~~Reports move into storage too; use a local-filesystem adapter for development~~

**T1.5 Audit log** · High · M · Depends: T1.1 · Status: DONE (2026-10-13)

*Decision: DEC-43. How it works: setup-and-architecture.md §2.10, database.md §2.2 (`audit_log`).*

- [x] `audit_log` table (migration `c3f8a1d6e925`): id, occurred_at, actor_id (FK users, SET NULL; null = the system), actor_email (a copy that survives the user), action, entity_type, entity_id, course_id and class_id (plain UUIDs, no foreign keys, so entries survive cascading deletes), before / after (JSONB), summary, request_id. Indexes on (class_id, occurred_at desc), (entity_type, entity_id), (actor_id).
- [x] Append-only: a Postgres trigger raises on UPDATE and DELETE of `audit_log` rows (this replaces the "database grants" first planned). The one update it lets through is `actor_id` becoming NULL with nothing else changed, which is what removing a user does through the foreign key. TRUNCATE in `scripts/reset_data.py` stays allowed.
- [x] One helper, `services/audit.record(db, user, action, entity, before=, after=, summary=, course_id=, class_id=)`, called in the same transaction as the change from every service write: `course.create` / `course.update` / `course.delete`, `class.create` / `class.update` / `class.delete`, `assessment.create` / `assessment.update` / `assessment.delete`, `cp.upload`, `cp.replace`, `qp.extract`, `qp.replace`, `marks.upload`, `marks.replace`, `cp.verify`, `cp.reopen`, `qp.verify`, `qp.reopen`, `attainment.generate`, `report.download`. The worker's job completion writes `cp.upload` / `cp.replace` / `qp.extract` / `qp.replace` with the job's owner as actor.
- [x] Simple edits store only the changed fields; bulk data (course policy contents, questions, marks) stores counts and ids — never mark sheets or student names. An edit that changes nothing, a refused request and a failed job write no entry.
- [x] `request_id`: the HTTP middleware gives every request a UUID, returns it in `X-Request-ID` and the helper stores it (null for the worker).
- [x] Read endpoints: `GET /classes/{id}/audit` and `GET /assessments/{id}/audit` (owner / admin, others 404; newest first; `?limit=&before=`, the answer carries `next_before`); `GET /audit` (admin only, others 404; filters `actor`, `action`, `course`, `date_from`, `date_to`) for T1.6.
- [x] UI: a collapsible "History" panel (lucide `History`), collapsed by default, on the class page and the assessment workspace: the last 20 entries as a compact timeline — an icon per kind of action, the summary, who, a relative time ("2 h ago", exact time on hover) — with "Load more".
- **Also logged, beyond the brief:** the remaining delete endpoints (`qp.delete`, `marks.delete`, `attainment.delete`, `report.delete`), and one `assessment.create` per card made by the "Create assessments from course policy" button.
- **Not done:** the free-text "reason" from the first plan (there is no place in the UI that asks for one yet). Edits to a single CO, question or mark do not exist until T2.1 / T3.4; they must call `audit.record` when they are built.
- **Files:** `models/audit_log.py` (new), `services/audit.py` (new), `schemas/audit.py` (new), `routes/audit.py` (new), `alembic/versions/c3f8a1d6e925_audit_log.py` (new), `main.py`, `services/course_service.py`, `class_service.py`, `assessment_service.py`, `cascade_delete.py`, `course_policy_service.py`, `question_service.py`, `marks_upload_service.py`, `attainment_calc_service.py`, `report_service.py`, `routes/reports.py`; frontend `services/audit.ts` (new), `components/shared/HistoryPanel.tsx` (new), the class page and the assessment workspace page
- [x] Tests: `backend/tests/test_t15_audit.py` — each listed action writes exactly one entry with the right actor, action and summary; entries survive deleting the class and the course (and the user); UPDATE / DELETE on `audit_log` is rejected, TRUNCATE is not; other faculty get 404 on a class's and an assessment's audit; the admin `/audit` filters; pagination; the worker's job completion is logged with the owner as actor; no student name, roll number or mark value is in the log.
- Done when: the history of a class or an assessment can be displayed. ✔ (not checked in a browser by the agent)

**T1.6 Admin panel** · High · L · Depends: T1.1, T1.5 · Status: DONE (2026-10-13)

*Decision: DEC-44. How it works: setup-and-architecture.md §2.8 (Admin panel), database.md §2.2 (`users`).*

- [x] `users` gained `is_active` (default true), `must_change_password` (default false) and `last_sign_in_at` (migration `e5b1c7d4a236`). `last_sign_in_at` is copied from the access token's issue time on a request, at most once an hour per user.
- [x] Supabase Admin API wrapper `backend/auth/admin_client.py` (`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`): create user (email, password, `email_confirm: true`), update password, ban / unban, delete. The service-role key is used only in the backend and is never logged; neither are passwords.
- [x] Every `/api/v1/admin/*` route is ADMIN only; anyone else gets 404.
  - [x] `GET /admin/users` (search by name / email, filter by role and status) → name, email, role, active, courses owned, last sign-in, created
  - [x] `POST /admin/users {full_name, email, role}` → creates the sign-in account with a generated temporary password, returned once in the response and never stored or logged; `must_change_password = true`
  - [x] `PATCH /admin/users/{id} {full_name?, role?}`
  - [x] `POST /admin/users/{id}/deactivate` and `/reactivate` (ban / unban in Supabase too). A deactivated user gets 401 on every API call, even with a valid token.
  - [x] `POST /admin/users/{id}/reset-password` → a new temporary password returned once; `must_change_password = true`
  - [x] `DELETE /admin/users/{id}` — only when they own no courses (else 409 "Transfer their N courses first."); deletes the sign-in account and the `users` row; their audit entries keep `actor_email`
  - [x] `POST /admin/courses/{id}/transfer {new_owner_id}` — the new owner must be an active user; a slug the new owner already uses gets the usual -2 suffix; the same course code twice is a 409
  - [x] `GET /admin/courses` → every course with its owner and class counts
- [x] Safety: an admin cannot deactivate, delete or demote themself, and the last active ADMIN cannot be deactivated, demoted or deleted (409 with a clear message).
- [x] Every admin action writes an audit entry (`admin.user.create` / `update` / `deactivate` / `reactivate` / `reset_password` / `delete`, `admin.course.transfer`) with no password in it.
- [x] First-login password change: `/me` returns `must_change_password`; the frontend keeps the user on `/profile` with a required "Set a new password" form and sends every other page back there; after Supabase `updateUser` succeeds it calls `POST /me/password-changed`, which clears the flag.
- [x] Frontend `/admin` (admins only; others are redirected to `/dashboard`), with back arrow and breadcrumb; "Admin panel" link (lucide `ShieldCheck`) on `/profile` and next to the navbar avatar, for admins only. Tabs:
  - [x] Users — table (name, email, role badge, status badge, courses, last sign-in) with search and filters; "Add faculty" (name, email, role → the temporary password once, with Copy and "Share it securely; they must change it on first login."); row ⋮ menu: Edit, Reset password, Deactivate / Reactivate (confirm), Delete (typed-email confirm; disabled with a tooltip while they own courses)
  - [x] Courses — table (course, code, owner, classes) with "Transfer" (pick an active user)
  - [x] Activity — the global audit log (`GET /audit`) with filters (user, action, course, date range) and "Load more"
- **Files:** backend `auth/admin_client.py` (new), `services/admin_service.py` (new), `schemas/admin.py` (new), `routes/admin.py` (new), `alembic/versions/e5b1c7d4a236_user_admin_fields.py` (new), `models/user.py`, `auth/dependencies.py`, `routes/me.py`, `schemas/user.py`, `services/audit.py`, `services/errors.py`, `main.py`, `models/slugs.py` (`admin` is a reserved course slug); frontend `app/(teacher)/admin/page.tsx` (new), `components/admin/` (new: `UsersTab`, `CoursesTab`, `ActivityTab`, `shared`), `services/admin.ts` (new), `services/me.ts`, `components/providers/AuthProvider.tsx`, `app/(teacher)/profile/page.tsx`, `components/dashboard/Navbar.tsx`, `lib/routes.ts`
- [x] Tests: `backend/tests/test_t16_admin.py` (Supabase admin client mocked) — non-admin gets 404 on every admin route; create returns a temporary password once and sets `must_change_password`; a deactivated user gets 401; reset password; delete blocked while owning courses; transfer changes the owner and the old owner loses access; last-admin and self protections; audit entries without passwords; last sign-in at most once an hour; the wrapper's own requests and error messages.
- **Security follow-up (2026-10-13):** the backend now enforces the password change — while `must_change_password` is true every `/api/v1` route answers 403 `PasswordChangeRequiredError` ("Password change required") except `GET /me` and `POST /me/password-changed`, and the frontend sends that 403 to the profile page's required form. Deleted users cannot come back — `DELETE /admin/users/{id}` records the id in the new `deleted_users` table (migration `f8d3a6b2c417`); a token whose subject is in it gets 401 and the first-request rule does not recreate the `users` row.
- **Known limits:** `POST /me/password-changed` trusts the app (the backend cannot see that Supabase really changed the password). A user's name is not pushed back to Supabase's own metadata.
- Done when: an admin can manage users and course ownership without touching Supabase or the database directly. ✔ (not checked in a browser or against a real Supabase project by the agent)


### End-of-phase verification (pending, needs a network that reaches Supabase)

Phase 1 was built on a machine that could not reach the Supabase database: T1.3, T1.5 and T1.6 were verified only on a throwaway local Postgres (T1.6 with the Supabase Admin API mocked), and nothing was opened in a browser. Before Phase 1 is called finished:

- [x] T1.3 migration `a9c4e2f7b618` (`jobs`) applied to Supabase
- [ ] Run the full `python -m pytest backend/tests -q` against Supabase
- [ ] T1.3 app checks (with `npm run dev` and Ollama running):
  - [ ] upload a Course Policy and watch the worker's steps change live in the class wizard
  - [ ] close the tab mid-extraction and return: the progress (or the finished class) is shown
  - [ ] extract a Question Paper and watch its steps change live
  - [ ] with Ollama stopped, an upload shows the "AI service is not running" message
- [ ] T1.5: apply migration `c3f8a1d6e925` (`audit_log`), then open the History panel on a class page and on an assessment workspace and check that the actions just made are listed
- [ ] T1.6: apply migration `e5b1c7d4a236` (`users.is_active`, `must_change_password`, `last_sign_in_at`); make sure `SUPABASE_SERVICE_ROLE_KEY` is in the root `.env`
- [ ] T1.6 follow-up: apply migration `f8d3a6b2c417` (`deleted_users`); then check that a user with a temporary password who opens any page other than `/profile` is sent back to it, and that a deleted user who is still signed in is signed out on their next click
- [ ] T1.6 admin panel checks (signed in as an admin):
  - [ ] the "Admin panel" link shows for an admin and not for faculty; a faculty user who opens `/admin` lands on `/dashboard`
  - [ ] "Add faculty" shows a temporary password once; sign in with it in another browser: only `/profile` opens until a new password is set, then the dashboard does
  - [ ] "Reset password" gives a new temporary password and the old one stops working
  - [ ] Deactivate a user: they are signed out / cannot sign in; Reactivate lets them back in
  - [ ] Transfer a course: it appears for the new owner and disappears for the old one; then Delete the old owner (blocked until they own no courses)
  - [ ] the Activity tab lists these actions and the filters narrow them


### Phase 2 — Human review of CP/QP

*Note (2026-10-12): CP review = full page (decided, DEC-42) — the Course Policy review screen is its own page, not a modal or a side panel. Uploads are already background jobs (T1.3); original files are not stored (DEC-41).*

**Design (Audit §8):**

Workflow: Upload → file stored, job queued, UI shows progress → Extraction saves result as **DRAFT** (each field records method: table, regex, LLM, page, source text, confidence) → Review (everything editable, drafts autosave, validation runs continuously) → Decision: **Approve** (only with zero blocking errors; each warning needs a note) or **Reject** (needs a reason; offers re-extract, enter manually, or different file) → After approval: version is locked; changes go through "Create revision" which makes new DRAFT; approving it marks old version SUPERSEDED.

*CP review screen:* PDF viewer (pdf.js) on the left jumping to source page when a field's source badge is clicked. Right tabs: Metadata, COs (code, description, order), POs and PSOs, CO×PO/PSO grid (each cell –/1/2/3 color-coded, with bulk fill for row/column), Assessment scheme. Every field has a source badge (Table p.4, AI, Regex, "Edited by X"), original value on hover, "Reset to extracted", and a diff from previous version.

*QP review screen:* Question table with question number, text (expandable), marks, section, parent/child indentation, optional-question group ("attempt k of n"), CO multi-select limited to approved CP, optional Bloom's level. Row actions: add, split, merge, delete, reorder, assign CO to several selected rows. Totals bar: compulsory marks plus best k from each optional group, compared with assessment's total marks. Rows without a CO are highlighted.

*Validation rules:*

| Scope | Blocking | Warning (needs a note) |
|---|---|---|
| CP | At least one CO; CO/PO/PSO codes unique and well-formed; every CO has a description; strengths 1–3; every mapping points to an existing CO/PO/PSO | A CO with no PO mapping; PO list isn't PO1–PO12; extracted course code differs from Course.code; no PSOs |
| QP | At least one question; question numbers unique; marks above 0; every scorable question has at least one CO from approved CP; a parent and sub-parts not both scorable; optional group has k-of-n rule | Total marks differ from assessment's total (can be overridden); marks in non-0.5 steps; one CO holds >60% of marks |

- **T2.1 Review / edit / approve APIs** · Critical · L · Depends: T1.2, T1.5 · Status: DONE (2026-10-14)

  *Decisions: DEC-45 (verify refused while blocking errors exist), DEC-46 (a used CO/PO/PSO can't be deleted until re-mapped), DEC-47 (no edit-clash protection), DEC-48 (optional groups store "choose k"). How it works: courses-and-classes.md §2.2, assessments.md §2.3, database.md §2.2.*
  - [x] Field-level create/update/delete for CP metadata, COs, POs, PSOs, the mapping grid and assessment scheme: `PATCH /course-policies/{id}`; `POST` / `PATCH` / `DELETE /course-policies/{id}/course-outcomes[/{oid}]`, `…/program-outcomes[/{oid}]`, `…/program-specific-outcomes[/{oid}]`; `PUT /course-policies/{id}/mapping` (one cell, strength 1–3, null clears); `POST /course-policies/{id}/assessment-scheme`, `PATCH` / `DELETE …/assessment-scheme/{index}` (the scheme stays in `course_policies.assessment_scheme`; assessment cards already created are untouched). Codes are stored upper-case, must be well-formed (422) and unique within their list (409). Deleting a CO/PO/PSO that a mapping cell or a question's CO tag still uses → 409 naming each use.
  - [x] Question create/update/delete and reorder: `POST /assessments/{id}/questions/manual` (the plain `POST …/questions` stays the upload), `PATCH` / `DELETE …/questions/{qid}`, `PUT …/questions/reorder`, `PUT …/questions/{qid}/co-tags` (COs of the class's CP only, else 422). Question numbers are unique as marks columns match them ("Q1" = "1") → 409. Adding or deleting a question, or changing its marks, is refused (409) while marks or a calculation exist for the assessment. No bulk edit endpoint: the UI sends one request per row.
  - [x] Optional groups (DEC-48): new `question_groups` table and `questions.group_id`; `GET` / `POST /assessments/{id}/question-groups`, `PATCH` / `DELETE …/question-groups/{gid}`; at least 2 questions and 1 ≤ choose_count ≤ members − 1 (else 422); a question in another group → 409. Deleting the question paper or replacing it deletes its groups.
  - [x] `validate` and `approve`: `GET /course-policies/{id}/validate` and `GET /assessments/{id}/questions/validate` → `{errors, warnings}`, each `{code, message, ref}` (`ref` = `{kind, id, label}` or null), from the validation table above. QP total = compulsory marks + best `choose_count` of each group, compared with the assessment's total (warning). The existing approve endpoints run it first: any error → 409 with the list in `error.details.errors`; warnings don't block.
  - [x] Any edit to an APPROVED CP or QP sets it back to DRAFT and clears reviewer and date.
  - [x] Provenance: an edited row gets `method = "manual"` plus `edited_by` / `edited_at` and keeps `original_value` (the first extracted value, never overwritten); a row added by hand is `manual` with `original_value` null.
  - [x] Every write is audited: one `cp.edit` / `qp.edit` entry with the changed fields (ids, codes and question numbers; no student data); an edit that changes nothing, a refused request or another teacher's 404 writes none.
  - ~~`reject` and `revise` actions~~ — not built: without versioning (DEC-27, DEC-28) "reject" is "Replace" or editing, and "revise" is "Reopen" (T1.2).
  - ~~Conflict detection via a `version` column and `If-Match`~~ — dropped (DEC-47): last save wins.
  - Error bodies may now carry `error.details` (the validation errors, the uses of a CO); new `InvalidInputError` → 422.
  - Migration `b9e2d4f7a813` (question_groups + questions.group_id), **written, not applied**.
  - **Files:** `services/course_policy_edit_service.py` (new), `services/question_edit_service.py` (new), `services/review_validation.py` (new), `services/provenance.py`, `services/course_policy_service.py`, `services/question_service.py`, `services/errors.py`, `main.py`, `routes/course_policies.py`, `routes/questions.py`, `schemas/course_policy.py`, `schemas/question.py`, `schemas/common.py`, `models/assessment.py`, `models/__init__.py`, `alembic/versions/b9e2d4f7a813_question_groups.py` (new)
  - [x] Tests: `backend/tests/test_t21_review_edit.py` (27 tests) — every endpoint; other faculty 404 on all of them (no audit entry), anonymous 401, admin allowed; used CO/PO/PSO delete 409 with the exact message; approve blocked by errors, not by warnings; edits reset APPROVED → DRAFT; provenance manual with the extracted original kept; audit entries; group rules and totals; parent / sub-part rule; edits refused while marks exist.
  - **Known limits:** the extracted `choice_group` / `is_compulsory` are not turned into groups — the teacher creates the groups, and until then an extracted optional question counts as compulsory (the total-marks warning shows it). "Every scorable question has a CO from the *approved* CP" is checked against the class's CP whatever its status; requiring it to be approved is T2.4. Warnings are not acknowledged with a note.
  - Done when: every extracted field can be edited through the API, and approval is impossible while blocking errors exist. ✔

- **T2.2 CP review screen** (PDF beside editable tabs, validation panel, history) · High · L · Depends: T2.1, T1.4 · Status: DONE (2026-10-14)

  *Decisions: DEC-42 (full page), DEC-49 (verify only at the end of the review page; the panel links to it), DEC-45 (verify refused while errors exist). How it works: courses-and-classes.md §2.2 "Review page". T1.4 was dropped (DEC-41), so there is no PDF viewer: the page asks the teacher to keep the PDF open beside it.*
  - [x] Route `/[courseSlug]/[classSlug]/course-policy` (one course policy per class, so no policy id in the URL), built by `coursePolicyReviewPath` in `lib/routes.ts`; `course-policy` is a reserved assessment slug (`models/slugs.py` `RESERVED_ASSESSMENT_SLUGS`), so an assessment named "Course Policy" gets `course-policy-2`. Back arrow and breadcrumb (Dashboard / course / class / Course policy); no course policy → the shared not-found state.
  - [x] Header: the policy's course name, the verification badge, "Course policy of <class> · <year>", and the note "Keep your course policy PDF open beside this page to compare."
  - [x] Tabs Details | COs | POs & PSOs | CO-PO mapping | Assessment scheme (all kept mounted, so open row edits survive switching). Details: the policy's fields with Save / Cancel (the class's academic year shown read-only). COs, POs, PSOs: rows edited in place with Save / Cancel, Add, Delete with a confirm dialog; the API's 409 / 422 message ("CO3 is used in … Move these first.", "already exists", bad code) shown under that row. Mapping: CO × (POs | PSOs) grid; a click cycles – → 1 → 2 → 3 → – and saves at once (spinner on the cell, back to the old value on failure); colours from the brand red tokens `--color-strength-1/2/3`; legend "1 Low · 2 Medium · 3 High". Scheme: name, marks as written and rules editable like the COs, plus read-only Type, Marks (× n cards) and Scaled marks worked out by the backend's card rules (new `assessment_scheme_rows` on the CP read); note "Changing the scheme does not change existing assessment cards."
  - [x] Validation panel at the top, collapsible: `GET …/validate` on load and after every save; errors red, warnings amber; a click opens its tab and outlines the row / cell; error + warning counts on the tab labels (red when the tab has an error).
  - [x] Sticky bottom bar: "Mark as verified", disabled with a tooltip while errors exist; a 409 shows the returned list (each line opens its tab). Verified: "Verified · name, date", the note "Editing anything sets it back to Not verified." and "Reopen". Every save reloads the policy, so an edit to a verified policy shows "Not verified" at once.
  - [x] Unsaved row or detail edits: the browser asks before closing or reloading the tab, and an in-app link (back arrow, breadcrumbs, navbar) opens "Leave without saving?" (`hooks/useUnsavedChangesGuard.ts`).
  - [x] Class page: the Course Policy panel's "Mark as verified" / "Reopen" became one "Review course policy" button (lucide `ClipboardCheck`) linking to the page; badge, Replace and History unchanged.
  - ~~PDF viewer beside the tabs, "Reset to extracted", source badges, diff~~ — not built: no stored PDF (DEC-41), and provenance is not returned by the API.
  - [ ] History on the page itself — not built (the class page's History panel lists every `cp.edit`).
  - **Files:** `app/(teacher)/[courseSlug]/[classSlug]/course-policy/page.tsx` (new), `components/review/EditableTable.tsx`, `MappingGrid.tsx`, `ValidationPanel.tsx`, `CoursePolicyDetailsForm.tsx` (new), `hooks/useUnsavedChangesGuard.ts` (new), `components/class-dashboard/CoursePolicyPanel.tsx`, `app/(teacher)/[courseSlug]/[classSlug]/page.tsx`, `lib/routes.ts`, `services/coursePolicies.ts`, `services/apiClient.ts` (`apiPut`, `ApiError.details`); backend `models/slugs.py`, `services/course_policy_service.py` (`scheme_rows`), `schemas/course_policy.py`
  - [x] Tests: `test_ux04_slugs.py::test_assessment_slug_never_shadows_the_course_policy_page`, `test_t21_review_edit.py::test_course_policy_read_explains_each_scheme_row`.
  - **Known limits:** the browser's own back button is not intercepted by the unsaved-changes guard. If the class is renamed while the page is open, the page follows the rename to the class page (as `useRouteRecords` does for every page).
  - Done when: a teacher can fix any extracted value and approve without leaving the page. ✔ (not checked in a browser by the agent)

- **T2.2b CP review follow-up** (locked approval, step-by-step review, mapping counter, course sync, UI fixes) · High · M · Depends: T2.2 · Status: DONE (2026-10-14)

  *Decisions: DEC-52 (a verified CP is locked; admin-only unlock), DEC-53 (step-by-step review), DEC-54 (CP course name / code / abbreviation rename the course), DEC-55 (−/+ mapping counter), DEC-56 (original PDFs still not stored). How it works: courses-and-classes.md §2.2 "Review page".*
  - [x] Lock (backend): once APPROVED, every CP edit endpoint, `…/approve` (re-verify), `…/reopen` and a CP replace (`POST /classes/{id}/course-policy`, checked when queued and again when the job saves) answer 409 "This course policy is verified and locked. Only an admin can unlock it." Faculty reopen removed (`/reopen` kept as a deprecated route: 409 for a verified policy, a draft one unchanged). New `POST /course-policies/{id}/unlock`: admin only (anyone else, the owner included, 404) → DRAFT, reviewer and date cleared, audited as `cp.unlock`; a draft policy is returned unchanged with no entry.
  - [x] Approval UI: "Mark as verified" opens a confirm dialog — "Once verified, this course policy is locked. You won't be able to edit, replace or re-verify it. Only an admin can unlock it." — with the class name typed to confirm ("Verify and lock"). Class page panel: verified → the badge "Verified · <name>, <date>" is the link to the page (read-only) in place of "Review course policy", and Replace is hidden; draft → "Review course policy" and Replace as before. Review page when verified: read-only (no Edit / Add / Delete, no mapping counters, details shown only), a "verified and locked" note in place of the checks panel, no Reopen; admins get "Unlock" (with a confirm). The "Keep your course policy PDF open…" and "Editing anything sets it back…" notes are gone.
  - [x] Steps: Details → COs → POs & PSOs → CO-PO mapping → Assessment scheme, with a step indicator (number, ✓ once confirmed, error / warning count; each step clickable). Each step has Back and "Looks correct, next" (disabled while the step has errors or unsaved edits; the last step has "Looks correct"). Saving an edit in a confirmed step un-confirms it. "Mark as verified" is only on the last step and enabled when every step is confirmed, there are no errors and nothing is unsaved. The current step and the confirmed ones are kept per course policy in `localStorage` (`attainx.cp-review.<id>`, wrapped in try/catch; without storage the review starts at step 1). Unlocking starts the confirmations again.
  - [x] Mapping grid: each cell is a − n + counter; an empty cell shows only + (→ 1); + stops at 3; − at 1 clears. Saved per click, back to the saved value on failure.
  - [x] Course sync: a CP edit of course name, code or abbreviation also renames the Course in the same transaction (its slug regenerates; a cleared field leaves the course alone), audited as `course.update` on the course (with the new slug, filed under the class). A code the owner already uses on another course → 409 "You already have a course with code '…'." with `error.details.field = "course_code"`, shown under the Course code field; nothing is saved. A changed course or class slug is followed to the same review page (`useRouteRecords(…, { subPath: "/course-policy" })`) — this also fixes T2.2's "rename sends the page to the class page".
  - [x] Shared data: after every save the page calls the new `DataProvider.refreshCourse(courseId, classId)` (courses, totals, the course's classes, the class's assessments), so cards, titles and breadcrumbs show the new values without a reload; the QP review reads the CP's COs fresh when it opens.
  - [x] Fixes: the bottom bar is fixed to the viewport and `<body>` gets bottom padding equal to its height (ResizeObserver), so nothing — page or footer — stays hidden under it. Close × rotation 200 ms ease-out (was 300 ms).
  - [x] Admin activity filter and History panel know `cp.unlock` (lucide `LockOpen`); the activity filter also lists `cp.edit`.
  - **Files:** backend `services/course_policy_service.py` (`LOCKED_MESSAGE`, `require_unlocked`, `require_class_policy_unlocked`, `unlock_course_policy`, reopen refuses), `services/course_policy_edit_service.py` (`_editable_policy`, `_sync_course`; the "back to DRAFT" step removed), `services/job_service.py`, `routes/course_policies.py`; tests `test_t21_review_edit.py`, `test_t12_review.py`, `test_t15_audit.py`. Frontend `course-policy/page.tsx`, `components/review/MappingGrid.tsx`, `EditableTable.tsx`, `CoursePolicyDetailsForm.tsx` (`readOnly`, field errors), `components/class-dashboard/CoursePolicyPanel.tsx`, `components/providers/DataProvider.tsx`, `hooks/useRouteRecords.ts`, `services/coursePolicies.ts` (`unlockCoursePolicy`; `reopenCoursePolicy` removed), `components/shared/HistoryPanel.tsx`, `components/admin/ActivityTab.tsx`, `components/shared/ModalCloseButton.tsx`, `app/globals.css`. No migration.
  - [x] Tests (252 in all: 5 new, 1 replaced): `test_a_verified_course_policy_is_locked` (17 requests → 409, nothing changed), `test_replace_is_refused_when_the_policy_was_verified_after_queueing`, `test_only_an_admin_can_unlock`, `test_course_policy_details_rename_the_course`, `test_course_code_already_used_by_the_owner_is_refused`; `test_edit_puts_an_approved_course_policy_back_to_draft` replaced by the lock test; the reopen tests in `test_t12_review.py` / `test_t15_audit.py` now check unlock.
  - **Known limits:** step confirmations live in this browser only (another device starts at step 1); the browser's back button is still not intercepted by the unsaved-edit guard.
  - Done when: a verified course policy cannot change until an admin unlocks it, and verifying needs every step confirmed. ✔ (not checked in a browser by the agent)

- **T2.3 QP review screen** (replaces the mock dialog) · High · L · Depends: T2.1 · Status: DONE (2026-10-15)

  *Decisions: DEC-63 (a verified question paper is locked; admin-only unlock), DEC-64 (review = 2-step modal on the workspace), DEC-65 (group suggestions from the extracted `choice_group`), DEC-66 (admin redesign is Phase 6). How it works: assessments.md §2.3 "Review modal".*
  - [x] Lock (backend, like DEC-52): once APPROVED, every question / CO-tag / reorder / group edit, `…/questions/approve` (re-verify), `…/questions/reopen`, `DELETE …/questions` and a QP upload / replace (`check_question_upload`, so checked when queued and again when the job saves) answer 409 "This question paper is verified and locked. Only an admin can unlock it." Faculty reopen removed (`/reopen` kept as a deprecated route: 409 for a verified paper, a draft one returned unchanged, no audit entry). New `POST /assessments/{id}/questions/unlock`: admin only (anyone else, the owner included, 404) → DRAFT, reviewer and date cleared, audited as `qp.unlock`; a draft paper is returned unchanged with no entry. T2.1's "an edit puts a verified paper back to DRAFT" removed (`question_edit_service._editable_assessment`).
  - [x] Workspace Question Paper card: after extraction, **Replace** and **Review question paper** (lucide `ClipboardCheck`) open the modal; the old "Mark as verified" / "Reopen" buttons are gone. Verified → the badge "Verified · name, date" replaces the button and opens the modal read-only; Replace hidden. Marks-only assessments (Project, Lab, ICA, …) have no QP card, so no button.
  - [x] Modal (`components/review/QuestionPaperReviewModal.tsx`): `Modal` size `full` (≈90vw × 90vh) with the assessment name + badge in the fixed header (`titleExtra`), the step bar fixed under it (`headerBelow`), scrolling body, fixed footer with the step controls. Checks panel from `…/questions/validate` with counts per step; a click jumps to the step and outlines the row / group.
  - [x] Step 1 Questions (`QuestionTable.tsx`): number, text (expand / collapse), marks, section, sub-parts indented under their parent ("Sub-part of …" in the editor), COs as clickable chips (only the class's CP COs, read fresh on open). Untagged scorable rows amber. Add, Edit, Undo, Delete (confirm; saved at once), move up / down within siblings (saved at once via `…/reorder`). Edits pending; "Looks correct, next" saves them (PATCH, then `co-tags` if changed; new rows via `…/manual`), errors stay under the row.
  - [x] Step 2 Optional groups & totals (`QuestionGroupsStep.tsx`): groups with label, member chips and "any k of n"; Add / Edit (pending) / Delete (confirm, at once). With no group yet, questions sharing an extracted `choice_group` show "Suggested from the paper: Q2–Q7 · any ?" — entering k and "Make it a group" adds it (dismissable). Totals bar: compulsory + best k of each group (pending edits included, same rule as the backend) vs the assessment's max marks: green when equal, amber otherwise.
  - [x] "Looks correct (, next)" saves the step and confirms it only if the step then has no errors (so a pending fix is never blocked by the error it fixes); "Mark as verified" on the last step, disabled while errors exist, steps are unconfirmed or edits unsaved; shared `VerifyConfirmModal` ("i-verify", lock text). Success → modal closes; the card's badge, the questions table and an open History panel reload (`onQpReviewed`, `HistoryPanel refreshKey`). Read-only when verified; admins see Unlock (shared `UnlockConfirmModal`). Closing with unsaved edits asks first; step progress per assessment in `localStorage` (`attainx.qp-review.<id>`).
  - [x] Shared with the CP page: `components/review/ReviewSteps.tsx` (the step bar) and `ReviewConfirmModals.tsx` (verify / unlock confirms) replace the CP page's inline copies. `Modal`: Escape now closes only the top dialog (a confirm inside the review no longer closes both).
  - [x] Mock "Map Questions" dialog: `QuestionMappingModal.tsx` was already removed in T0.7 and nothing references it — nothing to delete.
  - [x] Fix: the hard-coded `bg-[#F3F4F6]` behind the CP review step bar (the teacher layout's `<main>`, also the login page and the auth loading screen) is the new token `--color-page` (`bg-page`).
  - [x] Admin activity filter lists `qp.edit` and `qp.unlock`; History shows `qp.unlock` with `LockOpen`.
  - **Files:** backend `services/question_service.py` (`QP_LOCKED_MESSAGE`, `require_qp_unlocked`, `unlock_questions`, reopen refuses), `services/question_edit_service.py`, `routes/questions.py`; tests `test_t21_review_edit.py`, `test_t12_review.py`, `test_t15_audit.py`. Frontend `components/review/QuestionPaperReviewModal.tsx`, `QuestionTable.tsx`, `QuestionGroupsStep.tsx`, `questionPaper.ts`, `ReviewSteps.tsx`, `ReviewConfirmModals.tsx` (new); `components/shared/Modal.tsx`, `HistoryPanel.tsx`; `components/assessment-workspace/UploadSection.tsx`, `templates/MidtermAssessmentTemplate.tsx`, `templates/QuizAssessmentTemplate.tsx`; `app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx`, `course-policy/page.tsx`, `app/(teacher)/layout.tsx`, `app/login/page.tsx`, `components/providers/AuthProvider.tsx`, `app/globals.css`; `services/questions.ts` (review API calls, `unlockQuestions`; `reopenQuestions` removed); `components/admin/ActivityTab.tsx`. No migration.
  - [x] Tests (258 in all): `test_a_verified_question_paper_is_locked` (12 requests → 409 with the message, nothing changed, no `qp.edit`), `test_qp_replace_is_refused_when_verified_after_queueing`, `test_only_an_admin_can_unlock_a_question_paper`; `test_edit_puts_an_approved_question_paper_back_to_draft` replaced by the lock test; `test_t12_review.py` reopen test → `test_approve_and_unlock_question_paper`, replace test now unlocks first; `test_t15_audit.py` checks the `qp.unlock` entry and that reopen writes none.
  - **Known limits:** calculation is not yet blocked by an unverified question paper — that is T2.4. Step confirmations live in this browser only. No PDF beside the table (DEC-41). Bulk "assign CO to several rows", split and merge from the design are not built. The CP review page still disables "Looks correct, next" while its step has errors even when a pending edit would fix them (the QP modal saves first and checks again); worth the same fix there.
  - Done when: a teacher can correct every question, its COs and the optional groups, see the total against the assessment's max marks, and verify; the verified paper is locked. ✔ (not checked in a browser by the agent)

- **T2.3b QP review fixes from the DM MT-1 paper** · High · M · Depends: T2.3 · Status: DONE (2026-10-15)

  *Decisions: DEC-67 (parents are scored via their sub-parts), DEC-68 (groups are made of top-level questions). How it works: assessments.md §2.3.*
  - [x] **Where the CO tags were lost:** (1) our save path — `question_service.persist_questions` looked tags up by exact code (`co_by_code.get("CO1")`) while the CP's CO codes are saved exactly as the CP extraction returned them; a CP saved as "CO-1" / "CO 1" matched nothing and every tag went to `unmapped_co_tags`. Fixed: `co_keys()` reads the CO number on both sides ("CO-1", "CO 1", "co1", "[CO01]", "CO1, CO-2"), so tags match the CP's own code. (2) Extraction (not changed, reported in manav-backlog.md): the QP prompt (rule 6) makes the LLM drop parent headings, so a CO printed beside "Q2" (not beside Q2(a)/(b)) is dropped with it, and no parent links are returned. When the pipeline does return such a heading (marks null) its CO now reaches its untagged sub-parts.
  - [x] Hierarchy on save (`_save_extracted_questions`): levels read from the question numbers (`question_path`: "Q1(a)(i)" → 1 / (a) / (i)); missing parents added as `derived` rows (provenance method `derived`, the heading's text if the pipeline returned one) with marks = sum of their leaves and the choice label / compulsory flag their leaves share; every row linked by `parent_question_id`; display order puts each parent just before its first sub-part.
  - [x] Scoring (DEC-67): `PARENT_AND_SUBPARTS_SCORED` removed — a question with sub-parts needs no CO and its own tags are ignored; CO tags on it → 422; adding a sub-part (or making a question one) removes the new parent's tags (`parent_co_codes_removed` in the `qp.edit` entry). Totals already counted leaves only. `attainment_calc_service` passes only leaves to the engine (a marks column for the parent still resolves as before).
  - [x] Groups (DEC-68): members must be top-level questions (else 422). New `GET /assessments/{id}/question-groups/suggestions` → top-level questions sharing an extracted choice label (own, or common to all their sub-parts), compulsory ones skipped, one suggestion per set, none while a member is grouped; flat papers saved before T2.3b get none (a "Q2(a)" number counts as a sub-part).
  - [x] Review modal: parent rows show their leaf sum greyed and "Scored via sub-parts" instead of the CO chips; the group picker lists only top-level questions (selected: brand-red chip with ✓; others muted), each with its marks, "any k of n" with n = selected; suggestions come from the endpoint; totals line "Compulsory 4 + best 2 of {Q2, Q3, Q4} 6 = 10 marks".
  - **Files:** backend `services/question_service.py` (`co_keys`, `question_path`, `_save_extracted_questions`), `services/question_edit_service.py` (`suggest_groups`, parent tag rules, top-level groups), `services/review_validation.py`, `services/attainment_calc_service.py`, `services/provenance.py` (`derived`), `routes/questions.py`, `schemas/question.py`; tests `test_t23b_qp_structure.py` (new), `test_t21_review_edit.py`. Frontend `components/review/QuestionTable.tsx`, `QuestionGroupsStep.tsx`, `QuestionPaperReviewModal.tsx`, `questionPaper.ts`, `services/questions.ts`. No migration.
  - [x] Tests (271 in all, 9 new, 1 rewritten): synthetic DM MT-1 fixture → parents Q1, Q1(a), Q1(b), Q2–Q4 added and linked, marks 4 / 2 / 2 / 3; "CO-1" / "CO 1" / "co1" saved as CO1, the Q3 heading's CO on Q3(a)/(b); a CP with codes "CO-1"/"CO-2" still matches; parents need no CO; leaves-only total 13 → 10 with {Q2, Q3, Q4} any 2, then verify; sub-part groups and parent tags → 422; exactly one suggestion {Q2, Q3, Q4}, none once grouped, none on a flat old paper; 404 for other faculty. `test_question_paper_parent_and_sub_parts` rewritten for DEC-67.
  - **Known limits:** papers saved before T2.3b keep their flat rows (no parents, no suggestions) until re-extracted. A suggestion leaves k empty for the teacher (the label's "any two" is not read). Not checked in a browser or on the real MT-1 PDF.

- **T2.4 Workflow gates** (nothing calculated from unreviewed data) · Critical · M · Depends: T2.1 · Status: DONE (2026-10-15)

  *Decisions: DEC-69 (gates CP → QP → marks → Generate), DEC-70 (marks verified and locked), DEC-71 (unlock deletes dependent results), DEC-72 (extraction problems are Manav's P0). How it works: assessments.md §2.3–2.4, courses-and-classes.md §2.2.*
  - [x] QP extraction / replace needs an APPROVED CP: 409 "Verify the course policy first." (`workflow.require_cp_verified` in `question_service.check_question_upload`, so checked when queued and again when the job saves).
  - [x] Marks upload / replace needs an APPROVED QP: 409 "Verify the question paper first."; a marks-only assessment (type in `assessment_scheme.MARKS_ONLY_TYPES`: Project, Lab Exam, ICA …) needs the APPROVED CP instead.
  - [x] Generate needs APPROVED CP, QP (not for marks-only) and marks: 409 "Verify the course policy, question paper and marks first, then generate attainment." with `error.details.missing`.
  - [x] Marks verification (DEC-70): `assessments.marks_review_status` / `marks_reviewed_by` (FK users, SET NULL) / `marks_reviewed_at`, migration `d2a7c5e8f914` (**written, not applied**). New / replaced upload → DRAFT. `GET /assessments/{id}/marks` (students × questions + summary), `GET …/marks/validate` (errors: `NO_MARKS`, `NO_STUDENTS`, `IMPORT_ERROR`; warnings: `IMPORT_WARNING`, `QUESTION_WITHOUT_MARKS`), `POST …/marks/approve` (owner / admin, others 404, 409 with the errors), admin-only `POST …/marks/unlock` and `GET …/marks/unlock-impact`. Verified marks: replace, delete and re-verify → 409 "These marks are verified and locked. Only an admin can unlock them."; a QP replace (which deletes marks) too. Audited `marks.verify` / `marks.unlock`. The upload keeps a `skipped_row_count` per sheet for the summary.
  - [x] Unlock clears results (DEC-71): admin unlock of a CP (all the class's assessments), QP or marks (that assessment) deletes the dependent calculations and reports (rows and files) in the same transaction (`workflow.delete_results`); new admin-only `GET /course-policies/{id}/unlock-impact`, `GET /assessments/{id}/questions/unlock-impact`, `…/marks/unlock-impact` → `{calculations, reports}`, shown in the unlock confirm; the `cp.unlock` / `qp.unlock` / `marks.unlock` entry records `before.deleted`.
  - [x] CP codes (ours): "CO-1", "PO 2", "PSO–3" are well formed; codes are compared by type + number (`review_validation.code_key`) for duplicates, for the PO1–PO12 check and for the edit API's 409 ("CO1" clashes with "CO-1"). Removed from manav-backlog.md.
  - [x] CP review page (ours): "Looks correct, next" saves the step's pending edits, re-checks, and moves on only if the step has no errors; it is disabled only when the step has errors and nothing pending. Also fixed: `unconfirm` never removed a step from the confirmed list, so an edit did not un-confirm its step.
  - [x] Workspace: checklist above the upload cards "Course policy · Question paper · Marks", each Verified (name, date) / Not verified with its review (CP page link, QP modal, marks modal). QP card locked "Verify the course policy first" + link; Marks card locked "Verify the question paper first" + "Review question paper" (marks-only: "Verify the course policy first"). Marks card after extraction: "Review marks" opens `components/review/MarksReviewModal.tsx` (Summary & checks → Marks grid, read-only, Verify on the last step with the lock text + i-verify; admins Unlock with the counts); verified → the badge replaces the button and Replace is hidden. Generate disabled with a tooltip and a line naming what is not verified. The page reads the statuses itself (`review`) and passes them to the cards (`UploadWorkflowProps`). "ICA" added to the page's marks-only list.
  - [x] Manav's backlog: new "P0 — highest priority (blocks real use)" section with P0-1…P0-6 (QP-HIER, CO-1 tags, Q1(b)(ii) missing, nested numbering, choice rule + k, BL tags) on `test_qp/MTT1_25_A.pdf`.
  - ~~Downloading the marks template needs an APPROVED question set~~ — no marks template yet (T3.2 depends on T2.4 and will use the same gate). Done in T3.2: the download uses the marks-upload gate.
  - ~~A revised CP marks question sets "needs re-approval"; calculations "based on a superseded version"~~ — replaced by DEC-71 (unlock deletes the results).
  - **Files:** backend `services/workflow.py` (new), `services/marks_review_service.py` (new), `services/question_service.py`, `services/marks_upload_service.py`, `services/attainment_calc_service.py`, `services/course_policy_service.py`, `services/course_policy_edit_service.py`, `services/review_validation.py`, `routes/marks.py`, `routes/questions.py`, `routes/course_policies.py`, `routes/attainment.py`, `schemas/assessment.py`, `schemas/marks.py`, `schemas/common.py`, `models/assessment.py`, `alembic/versions/d2a7c5e8f914_marks_review_status.py` (new); tests `test_t24_gates.py` (new), `conftest.py` (`set_review`), `test_t02a_llm.py`, `test_t04_replace.py`, `test_t05_marks.py`, `test_t12_review.py`, `test_t13_jobs.py`, `test_t15_audit.py`, `test_t21_review_edit.py`, `test_t23b_qp_structure.py`. Frontend `components/review/MarksReviewModal.tsx` (new), `components/assessment-workspace/VerificationChecklist.tsx` (new), `components/review/ReviewConfirmModals.tsx` (`useUnlockImpact`, counts), `QuestionPaperReviewModal.tsx`, `components/assessment-workspace/UploadSection.tsx`, the three templates, `app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx`, `course-policy/page.tsx`, `components/shared/VerificationBadge.tsx` (`verificationDetails`), `components/admin/ActivityTab.tsx`, `services/marksUploads.ts`, `questions.ts`, `coursePolicies.ts`, `assessments.ts`.
  - [x] Tests (283 in all, 12 new): every gate 409 then success (QP, the job's re-check, marks, marks-only, Generate's `missing`), marks approve / lock (replace, delete, re-verify) / admin unlock (owner and others 404), marks grid, QP replace blocked by verified marks, unlock of marks / QP / CP deletes calculations and reports with audited counts, "CO-1" / "PO 2" accepted and "CO1" vs "CO-1" a duplicate. Existing tests open the gates with `conftest.set_review` where their flow does not walk through verifying.
  - **Known limits:** existing data is not backfilled (DEC-69): old calculations stay until the next unlock or replace. Marks-only uploads still match columns to questions (none) — the marks-only marks flow itself is unchanged. Not checked in a browser or against Supabase.
  - Done when: no calculation can use unreviewed data. ✔

- **T2.5 Failed jobs after reload (manual entry removed)** · Medium · M · Depends: T2.1, D-9 · Status: DONE (2026-10-15); manual entry removed in T4.3 (2026-10-17, DEC-94) except "Copy CP to other divisions" (open, needs D-9)

  *Decisions: DEC-74 (failed jobs stay visible until dismissed); DEC-94 (no manual entry — supersedes DEC-73: extraction then review/edit only). How it works: courses-and-classes.md §2.2, assessments.md §2.3, setup-and-architecture.md (Background jobs).*
  - [x] Failed jobs after reload: `jobs.dismissed_at` and `assessments.qp_manual_started_at` (kept unused), migration `e4c9a2b7d518` (**written, not applied**). `POST /jobs/{id}/dismiss` (same access as `GET /jobs/{id}`, others 404; 409 while queued / running). `GET /classes/{id}/jobs/active` and `GET /assessments/{id}/jobs/active` return the active job, else the latest failed one not dismissed, else null.
  - [x] UI: wizard step 2, the Course Policy panel and the Question Paper card show a failed job with its error and "Upload again" and "Dismiss" (`useClassPolicyJob().dismiss`, `dismissJob`), after a reload or in another browser too; "Setup incomplete" row shows "Extraction failed".
  - ~~Manual CP (`POST /classes/{id}/course-policy/manual`) and Manual QP (`POST /assessments/{id}/questions/start-manual`)~~ — removed in T4.3 (DEC-94): extraction only, then review/edit. The `assessments.qp_manual_started_at` column is left unused without a migration.
  - [ ] "Copy approved CP to other divisions" of the same course and year — open, waits for D-9.
  - ~~"Replace (see T0.13)" from an APPROVED version~~ — covered by DEC-52 / DEC-63: an admin unlocks first, then Replace works as for a draft.
  - **Files:** backend `routes/jobs.py`, `services/job_service.py`, `services/workflow.py`; frontend `components/classes/AddClassModal.tsx`, `components/class-dashboard/CoursePolicyPanel.tsx`, `components/assessment-workspace/UploadSection.tsx`.
  - Done when: failed jobs stay visible until dismissed, and failures can be dismissed or retried via re-upload. ✔

- **T2.6 More robust extraction** (unreadable / encrypted PDFs, multi-set papers, duplicate codes, confidence scores, accuracy check) · Medium · L · Depends: T1.3 · Owner: Manav · Status: TODO

  *Fixes B-24, B-25. Scope change 2026-10-15 (DEC-75, decided by Nidhi on the mentor's advice): PDF only — no OCR and no DOCX. Tracked in docs/manav-backlog.md.*
  - [ ] Detect scanned or empty PDFs (no readable text) and fail before the LLM is called, with "This PDF has no readable text. Enter it manually."
  - ~~Fall back to OCR (`ocrmypdf` / Tesseract)~~ — dropped (DEC-75)
  - [ ] Report encrypted PDFs clearly
  - ~~Convert DOCX files (LibreOffice headless or `python-docx`)~~ — dropped (DEC-75: PDF only)
  - [ ] Detect "Set A/B" papers and handle them as decided in D-8
  - [ ] Check for duplicate CO/PO codes (B-25)
  - [ ] Record a confidence score per field
  - [ ] Measure accuracy against approved (verified) documents

### Phase 5 — Hardening

**Design (Audit §13–14):**

*Security:* check file signatures not just extensions; cap uncompressed size of `.xlsx` (inspect zip entries) and PDF page count; parse inside worker with time and memory limits; sanitize filenames; rate-limit uploads and jobs per user. Web security: CSP, HSTS, `X-Content-Type-Options`, strict production CORS origins, cookies `SameSite`. Supply chain: pinned dependencies, Dependabot, `pip-audit` and `npm audit` blocking on high severity.

*Deployment:* Web app on Vercel or Node container; API container running uvicorn/gunicorn with no GPU; Worker container on GPU host next to Ollama handling one job at a time; Postgres on Supabase with point-in-time recovery; Files on Supabase Storage; Staging and production environments. CI builds images; migrations run as their own step before new version starts; Alembic migrations written to be backward-compatible (expand, then contract). Health: `/health/live`, `/health/ready` (checking DB, storage and LLM separately), queue depth and age of oldest job. Monitoring: JSON logs with request and job IDs and no document or personal text; Sentry for both frontend and backend. Metrics: extraction time and failure rate, how often reviewers correct each field, template rejection reasons, calculation failures, p95 latency.

- **T5.1 Upload hardening** · Medium · M · Status: DONE (2026-10-15)

  *Fixes S-04, S-05.*
  - [x] Check file signatures, not just extensions
  - [x] Cap the uncompressed size of `.xlsx` files (inspect their zip entries) and the page count of PDFs
  - [x] Parse inside the worker with time and memory limits; sanitize filenames
  - [x] Rate-limit uploads and jobs per user (e.g. `slowapi`)

- **T5.2 Privacy and retention** · Medium · S · Owner: Manav · Status: TODO

  *Fixes S-09.*
  - [ ] List every personal-data field; set retention periods for source files and reports
  - [ ] Allow export and deletion per class
  - [ ] Never send student data to the LLM (it isn't today — keep it that way)
  - [ ] Keep access logs; review compliance with India's DPDP Act 2023 (D-14)

- **T5.3 Performance** · Low · M · Owner: Manav · Status: TODO
  - [ ] Add pagination and indexes for new query paths
  - [ ] Load-test 300 students × 40 questions × 10 assessments

- ~~**T5.4 Deployment and monitoring**~~ — REMOVED (2026-10-17, DEC-96): capstone is a local laptop demo.

- ~~**Demo prep**~~ — DROPPED (2026-10-17, DEC-103): demo prep task dropped; remaining testing and hardening handed to Manav.

---

## 6. Marks & Attainment track

**Starts immediately after T5.1 upload hardening is complete** (DEC-77, supersedes DEC-30). Followed by the rest of Phase 5 (T5.2–T5.4). Phase 3 and Phase 4 below are moved here unchanged from §5.

Also part of this track:

- **NEW-08** (PARTLY FIXED 2026-10-16): Marks import counts 79 students; the DM MT-1 marks sheet (DM-final-MT1-in-format.xlsx) has 83. Investigate in the Marks & Attainment track. Also: extracted question count/IDs did not match the QP (DM MT-1). Since T3.2 the strict template means no rows are silently skipped (every row with a SAP ID or marks is saved or reported with its cell); re-check with the real DM MT-1 marks entered in the template.
- **T0.5 B-06 follow-up** (TODO): re-check the whole-question total column handling (parent Question rows created by the B-06 fix) against real marks sheets, so sub-part and whole-question marks are never duplicated or double-counted.

### Phase 3 — Standard marks template

**Design (Audit §9):**

*Template layout:* `AttainX_<CourseCode>_<Class>_<Assessment>_QSv<n>.xlsx` — Sheet `Instructions` (locked, steps, meaning of blank vs AB vs 0, decimal steps, how optional questions work, "don't insert or remove columns"), Sheet `Marks` (Row 1: assessment details locked; Row 2: question labels matching approved numbers; Row 3: CO tags; Row 4: max marks; Row 5: optional-group labels; Rows 6+: Student ID and Name pre-filled from roster locked, Status dropdown P/AB, one marks column per question, Total column formula locked; each marks cell accepts only 0 to max), Sheet `_meta` (very hidden: template ID, assessment ID, question set ID and version, question UUIDs in column order, generation time, HMAC signature).

*Upload checks (all reported together):* file must be `.xlsx` within size limits; `_meta` sheet present and signature valid; template belongs to this assessment; question-set version is the current approved one; header rows unchanged; student ID present/unique/on roster; status value valid; cell must be number/blank/AB; between 0 and question's max; allowed step (configurable); optional group attempted count ≤ k; completeness.

*Blank vs 0 vs AB:* blank = not attempted (excluded for optional questions); 0 = attempted, scored zero; AB = absent (policy for absent students set in D-3).

*As built (T3.2, DEC-79–DEC-82):* no Instructions sheet (one instruction line in row 6) and no roster pre-fill: the Marks sheet has the header block (rows 1–5), the table header in row 7 with Max marks / CO rows under it, 200 blank student rows with an editable Name, and a locked Final formula (compulsory + best k per group); no Status column (AB is typed in a marks cell); freshness is checked against the question paper's verified-at time instead of a question-set version (no versioning, DEC-37); student IDs are SAP IDs keyed within the class, not checked against a roster; no "allowed step" check. Details in assessments.md §2.4.

- **T3.1 Student roster** · High · M · Depends: T1.1, D-11 · Status: DROPPED (2026-10-16, DEC-81) — the marks template upload is the roster: students are created / updated by SAP ID when a template is saved (DEC-79 answers D-11).
  - ~~Roster page with add, edit and deactivate~~
  - ~~Roster import template (ID, name, optional email, status)~~

- **T3.2 Template generator** · High · M · Depends: T2.4 · Status: DONE (2026-10-16)
  - [x] `GET /assessments/{id}/marks-template.xlsx` (owner / admin; verified QP, marks-only: verified CP and max marks): header block (Exam, Course, Class, Total marks), table header SAP ID | Roll no | Name | one column per leaf question in paper order | Final, locked Max marks and CO rows, optional groups in the header note; marks-only: one "Marks" column
  - [x] 200 blank rows; validation (marks 0..max or AB, SAP ID digits); Final a locked best-k formula
  - [x] Very hidden `_meta`: assessment id, question ids in column order, the QP's verified-at time, template version, HMAC signature (`TEMPLATE_SIGNING_KEY`, generated by `npm run setup`)
  - [x] File name `AttainX_<course code>_<class abbreviation>_<assessment>.xlsx`
  - [x] `students.sap_id` (digits, unique per class), `roll_no`; `student_marks.absent` — migration `b7e4c1d9a352` (backfills `sap_id` where the identifier is all digits, lists the rest)
  - [x] Marks card: "Download template" (lucide `FileDown`) above the upload box
  - Done when: the template's columns exactly match the approved question set. ✔

- **T3.3 Template validator + dry-run import** · Critical · L · Depends: T3.2 · Status: DONE (2026-10-16)
  - [x] Collect every error with its cell instead of stopping at the first (SAP ID missing / not digits / repeated, mark not a number / AB / blank, outside 0..max, header changed); warnings: blank name, more than k attempted in a group (best k used)
  - [x] `POST …/marks-uploads?dry_run=true` returns the preview (students found, new vs existing, per-question attempted / absent, errors, warnings); "Check file" opens it in a modal, "Save marks" only without errors
  - [x] Committing writes students (by SAP ID) and marks in one transaction, records template version and file hash; marks start DRAFT; audited with counts only. ~~Stores the file~~ — originals are not kept (DEC-41).
  - [ ] Offer download of workbook with problem cells highlighted — not done (the preview lists every cell)
  - [x] Reject non-template files with "download the template" guidance; also a bad signature, another assessment's template, and a template older than the paper's last verification
  - [x] Heuristic parser off the main path: kept as an internal function in `marks_upload_service`, on no route (no admin helper yet)
  - Done when: a bad file is rejected with per-cell messages, and a good one imports exactly. ✔

- **T3.4 Marks review and correction** · Medium · M · Depends: T3.3, T1.5, D-10 · Status: DONE (2026-10-16)
  - [x] Marks grid (students × questions) with AB shown, editable in Review marks while not verified: click a cell (number, AB or clear), Tab / Enter to the next cell, wrong values in red, Final recomputed live (best k per group); "Looks correct" saves the pending edits, then the checks run again; same unsaved-changes warning as the other reviews; search by SAP ID / name
  - [x] `PATCH /assessments/{id}/marks/cells` (all or nothing, checked 0..max like the template, 422 per cell "SAP … · Q2(a): 3 is more than 1.5"), `PATCH /assessments/{id}/students/{student_id}` (roll no, name), `POST /assessments/{id}/marks/students` (add a missing student; SAP ID unique in the class), `DELETE /assessments/{id}/marks/students/{student_id}` (that student's marks for this assessment only); owner / admin, others 404; 409 when verified
  - [x] Audited `marks.edit` / `marks.student_add` / `marks.student_remove` with counts and ids only
  - ~~Cell edits with a reason~~ — no reason (DEC-83, answers D-10); every change is in the audit log
  - ~~Calculations based on edited marks flagged as out of date~~ — not needed: marks can only be edited while not verified, and Generate needs verified marks (DEC-69); an unlock already deletes the results (DEC-71)
  - Done when: a teacher can view and correct any mark before verifying, each change traceable in the History. ✔

### Phase 4 — Attainment engine v2 and reports

**Design (Audit §10):**

*Attainment workbook sheets (formulas are live):* Cover (course/class/year, assessment, CP and QP versions with approver/date, marks file name and hash, engine version, input hash, generator), Config (threshold %, level bands, absent/optional-question/multi-CO policies, CO→PO method, weights), COs & Mapping (CO/PO/PSO descriptions, CO×PO/PSO strength grid 1–3 color-coded), Question Paper (question, text, max marks, section, optional group, COs), QMap (question × CO matrix of 1s and 0s), Raw Marks (students × questions as imported with status), Question Analysis (threshold, attempted, passed, %, average), CO Attainment (%, level, target met), PO/PSO Attainment (strength-weighted CO level), Course rollup (class reports only: assessment weights, combined direct CO attainment, indirect, final CO and PO values), Audit (warnings, excluded questions/students with reasons, overrides with who/why, review and approval log).

*Checking the formulas:* openpyxl writes formulas but not computed values. CI recalculates each workbook in LibreOffice headless and checks that every formula result matches the engine within 0.01. The engine is the source of truth for the UI; the workbook is the source for auditors.

- **T4.1 Attainment engine v2 + live class attainment** · High · L · Depends: T3.4, D-3…D-7 · Status: DONE (2026-10-16)

  *Fixes B-11, B-12, B-13. The DLD template method; rules decided by Nidhi (DEC-84–DEC-90, answer D-3…D-7).*
  - [x] Pure engine `modules/attainment/engine.py` (Decimal, full precision, rounding only for display): only leaf questions; attained = mark >= 40% of the max (`ATTAINMENT_THRESHOLD = 0.40`, the one constant); attempted = a number entered (blank and AB left out); question % = attained / attempted × 100 (no attempts → no value, left out of averages); assessment CO % = simple average of the % of its questions (a two-CO question counts for both); class CO % = weighted average by the CP scheme marks (fallback: max marks); PO / PSO % = Σ(strength × CO %) / Σ strength over its mapped COs (unmapped → none). % only, no levels
  - [x] Generate rewritten on it (`services/attainment_calc_service.py`, version `v2-dld`): per assessment the question % (attempted, attained; NULL-able) and the CO %; gates and one-calculation-per-assessment kept; a legacy whole-question upload or nothing attempted → 422 with the reason
  - [x] `GET /classes/{id}/attainment`: per CO the weighted % with each contributing assessment's % and weight, per PO / PSO %, "based on N of M assessments"; worked out on read, so it follows every Generate, replace and unlock; owner / admin, others 404
  - [x] ~~TEE / ICA: no card from the CP scheme, never in class attainment~~ — **changed by T4.1b**: only the TEE (DEC-91, DEC-92); ICA cards are made as after T2.2c and count
  - [x] ~~Marks-only cards: "COs tested" required before Generate~~ — **changed by T4.1b**: all the CP's COs by default, no gate; editable in Edit assessment (DEC-93)
  - [x] UI: workspace question table (question, CO, attempted, attained, %) and CO % chips; class dashboard Attainment section (CO % cards with "from k assessments" and a tooltip of each assessment's % and weight, PO / PSO row, empty state "Generate an assessment to see attainment"), reloaded through DataProvider's `attainmentVersion` after Generate / replace / unlock / COs tested
  - [x] Fix from T3.4: the marks import warnings are worked out again after every correction (stale ones go)
  - ~~`attainment_configs` table and settings screen~~ — not needed: the rules are decided (DEC-84–DEC-90) and the threshold is one constant
  - Done when: Generate stores per-question and per-CO % by the DLD method, and the class dashboard shows live CO / PO / PSO %. ✔

- **T4.2 Class attainment workbook (DLD template)** · High · L · Depends: T4.1 · Status: DONE (2026-10-17)
  - [x] The class's end-of-semester workbook in the layout of docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx, with live formulas matching the T4.1 engine
  - [x] 5 sheets (Course Details, Mapping (POs+SOs), Assessment Tools(List), Details sheets per card, CO Attainment Analysis) with live formulas (COUNT, COUNTIF, INDEX/MATCH, SUMPRODUCT), dynamic weights, direct assessment tool averages, class CO % and PO/PSO tables
  - [x] Calculation parity verified with pycel formula evaluation matching pure engine numbers
  - [x] Generation gate (409 Conflict with pending list if any card uncalculated), file persistence under REPORTS_DIR, Document management, download endpoint and status endpoint
  - [x] Class dashboard UI with "Generate class report" button, pending tooltip, and attainment header alignment
  - [x] Template protection (lockStructure) and standardized template rejection messages
  - Done when: an auditor can change one mark in the workbook and see CO and PO values update consistently. ✔
  - **Target output (DEC-29):** Class-level end-of-semester workbook must follow docs/templates/NBA_Data_Collection_Template_DLD_DJ.xlsx: sheets Course Details, Mapping (POs+SOs), Assessment Tools(List), Class Test-1/Class Test-2/Lab Evaluation/Assignments/Mini Project (Details & Grades), Class Participation, CO Attainment Analysis. Exclude 'Survey Questions Mapping to COs' and 'Course feedback survey analysis'.


- **T4.4 UI/UX fixes from full-flow test** · Medium · S · Depends: T4.2 · Status: DONE (2026-10-17)
  - [x] Removed "Show on cards" choice from Course/Class add/edit forms; cards always show full name primary, abbreviation secondary (DEC-97).
  - [x] Add Class wizard Step 2 header ArrowLeft icon button returning to Step 1; removed footer Back button.
  - [x] Course Policy is source of truth for course name and code on extraction and verification (same transaction, audited `course.update`, slug follows automatically; non-blocking duplicate code warning if code taken by another course of same owner, DEC-98).
  - [x] Student counts dynamically sync from distinct student SAP IDs on marks upload/replace/edit across class card strength, course page Total Students, and course cards (DEC-99).
  - [x] Removed "COs tested" line from AssessmentCard and CosTestedPicker from EditAssessmentModal; backend keeps no-paper cards mapped equally to all CP COs by default (DEC-100).
  - [x] Quiz assessments do not auto-tag default CO1 (unprinted tags stripped in `question_service.py` with note for Manav regarding qp_parser_ai schema example); QP review modal shows banner on Step 1 to map questions (DEC-101).
  - [x] Class report Mapping (POs+SOs) grid outputs H/M/L with updated legend (Yellow-Low (1), Green-Medium (2), Blue-High (3) Mapping); Assessment Tools(List) simplified to Sr. No., Assessment Tool, Marks with target attainment % column removed (DEC-102).
  - Done when: full-flow test UI/UX fixes pass all checks, 367 backend tests pass. ✔

- **T4.5 Real class/course dashboards** · Medium · L · Depends: T4.1 · Status: TODO
  - [x] ~~`GET /classes/{id}/attainment-summary`~~ — done in T4.1 as `GET /classes/{id}/attainment` (CO, PO, PSO combined, with each assessment's share)
  - [ ] Add a course overview; replace the empty-state charts
  - [ ] Dashboard summary endpoint (fixes the N+1 loading): `GET /api/v1/courses?include=class_count,student_count` or `GET /api/v1/dashboard`
  - Done when: the class charts show real values, each linking to the calculations behind it.

- **T4.6 Calculation trace screen** · Medium · M · Depends: T4.1 · Status: TODO
  - [ ] Click a CO to see the questions that feed it
  - [ ] Click a question to see its counts, threshold and the student list
  - [ ] Show the settings, versions and warnings used; allow comparing two calculations
  - Done when: every displayed % can be traced to raw marks in three clicks or fewer.

---

## 7. Done log

Add one row per finished task or significant fix, newest at the bottom.

| Date | Task / ID | What changed | Commit | By |
|---|---|---|---|---|
| 2026-09-30 | — | Audit and plan written | `71e617a` | Manav |
| 2026-10-10 | H-1 (part) | Resolved leftover merge-conflict markers in `backend/modules/qp/llm_client.py`, `EditAssessmentModal.tsx`, `AddClassModal.tsx` (dropped the artificial 600 ms delay); compile and type-check clean | | Nidhi |
| 2026-10-10 | H-2 (part) | Smoke test up to class + CP creation; logged NEW-01…NEW-07, UX-01/02, FEAT-01/02, OPS-01 | — | Nidhi |
| 2026-10-10 | H-3 | Created this plan | | Nidhi |
| 2026-10-10 | H-3 | Docs refactored: audit evidence merged into PLAN.md §3; all module docs consolidated into 8 module docs + README; AUDIT_REFERENCE.md, PROJECT_OVERVIEW.md, and old individual module docs deleted | | Agent |
| 2026-10-10 | H-3 | Manav's tasks (T0.2, QF-4, QF-5) moved to docs/manav-backlog.md | | Nidhi |
| 2026-10-10 | QF-1 | Fixed assessment creation (NEW-01). Removed duplicate form inputs, moved payload mapping to services/assessments.ts, fixed Pydantic date type hint shadowing, and added 422 UI error display. | | Agent |
| 2026-10-11 | QF-2 | Fixed UUID titles/breadcrumbs and fake student counts (NEW-02, NEW-03). Course/class/assessment pages use real names and neutral fallbacks; added offline backend error banners with Retry; student count uses real listStudentsForClass count or "—" with tooltip.<br>Regression fixed: removed route param slug formatting fallback (`.split('-')`) in `frontend/app/(teacher)/[courseSlug]/[classSlug]/page.tsx` and `frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx`; now strictly shows `class_name`, "Division &lt;division&gt; · Semester &lt;semester&gt;", or neutral "Class". | | Agent |
| 2026-10-11 | T0.3 | Fixed B-07, B-17, B-18, B-22, S-06: Decimal fields serialized as JSON numbers via JsonDecimal (fixes NaN%); re-raised ServiceError/HTTPException in routes with generic 502 returning sanitized message; HTTP middleware ensuring 500s retain CORS headers; unified error response format; model_dump(exclude_unset=True) for PATCH allowing null clears; Literal statuses/types and Field validations on request schemas.<br>Follow-up (2026-10-12): the validation-error handler crashed with a 500 when a custom validator raised (the exception object in the error's `ctx` is not JSON serializable); `ctx` values are now converted to strings and the "Value error, " prefix is dropped from the message, so the client gets a 422 such as "Invalid abbreviation: This field cannot be null."; regression test added to `test_t03_errors.py`. | | Agent |
| 2026-10-11 | — | Assessment description field removed from UI and API (DB column kept, unused): removed from AddAssessmentModal, EditAssessmentModal, frontend types/services, and backend schemas; database column kept intact without migration (DEC-22). | | Agent |
| 2026-10-11 | T0.1 | Reproducible environment (fixes B-23): pinned `requirements.txt` to installed versions with `requests` added, created `requirements-dev.txt` with pinned `pytest` and `httpx`; added `backend/.python-version` (3.13); rejected `.xls` marks uploads with 400 and clear migration message (.xlsx only, DEC-23); created root `README.md` with Windows run steps and prerequisites. | | Agent |
| 2026-10-11 | T0.5 | Stop marks import losing data (fixes B-01, B-02, B-05, B-06, B-09, B-10): sub-part header detection requires empty student ID and >=50% sub-part labels (students named 'A' / Div A/B import); skip and report ID-less empty rows and Max Marks rows (warns on max_marks mismatch, excludes from students); reject rows with marks but no ID; shared `normalize_question_id` stripping Q/Q./spaces/dots for QP, marks, attainment; support whole-question column (B-06) as parent fallback; reject out-of-range marks with cell reference (B-09, collects all errors); blank names stay empty string never 'nan' (B-10); verified with 10 synthetic openpyxl tests. | | Agent |
| 2026-10-11 | T0.9 | Lock down legacy endpoints and API key (fixes S-02, S-03; decides D-16): legacy routes `/extract`, `/attainment`, `/attainment/report` registered on `legacy_router` and only included when `ENABLE_LEGACY_ROUTES=true` (default off -> 404); API key check uses `hmac.compare_digest`; documented that `NEXT_PUBLIC_*` is not a security boundary; verified with test in `test_t09_legacy.py`. | | Agent |
| 2026-10-11 | T0.6 | Fixed report generation bugs (B-08, B-14, B-15): built report from saved DB rows via `ReportContext` dataclass (program name, COs, POs, PSOs, and mappings correctly mapped to codes/strengths instead of raw AI keys); 409 OwnershipMismatchError if course policy class != calculation class; Question Attainment sheet has 1 row per question with joined COs (e.g. 'CO1, CO3'); absolute `REPORTS_DIR` directory (defaults to `<backend>/output/reports`); reuse existing report on download unless `regenerate=true` flag set; updated `DownloadSection.tsx` to reuse by default with separate regenerate option; verified with in-memory `test_t06_report.py`. | | Agent |
| 2026-10-11 | T0.7 | Stop showing fake data (fixes B-26, B-27): replaced mock class CO/PO charts with empty state until real calculation rollups exist; removed mock Quiz "Map Questions" dialog and file gate, displaying saved questions and CO tags read-only; workspace loads questions, latest calculation, and active Course Policy on mount (survives refresh); surfaces QP and marks validation warnings (untagged questions, unmatched columns, skipped rows, max marks warnings); requires confirmation to continue when untagged questions exist; displays real evaluated student count and "—" for max marks when empty; shows Course Policy name, status, and needs-review warning banner. | | Agent |
| 2026-10-11 | T0.8 | Safe class, CP, and delete lifecycle (fixes B-20, B-21, UX-01, UX-02; absorbs QF-3): added classes.setup_status ('draft' | 'active') and archived_at on classes and assessments via Alembic migration c0e8a71d2b34; two-step AddClassModal wizard (empty fields validated in step 1, sequential animated progress with elapsed timer and navigation guards in step 2); CP upload success activates class; direct visits to draft classes redirect to setup; CoursePolicyPanel with active status, version history, and new version upload; delete endpoints for inactive/unused CPs, calculations, and reports with 409 naming blockers; archive/unarchive for classes and assessments with data (confirm by typing name); verified with test_t08_lifecycle.py. | | Agent |
| 2026-10-11 | T0.10 | Test harness and CI: conftest.py with transactional rollback isolation (`db_session` connection + savepoint rollback, leaving 0 rows); FakeLLMProvider returning recorded synthetic CP & QP fixtures; app startup Ollama check mocked in tests (main.py untouched); data factories (make_course, make_class, make_assessment, make_questions); backend/scripts/reset_data.py TRUNCATE script with host display, confirmation, and report purge; .github/workflows/ci.yml with postgres:16 service container, Python 3.13, Node 20 (ESLint continue-on-error due to 4 pre-existing errors), and conflict-marker check outside prompts; H-4 dropped (DEC-26). | | Agent |
| 2026-10-11 | T0.13 | Atomic Course Policy replace and wipe class data: POST /classes/{id}/course-policy runs full extraction FIRST; on success, in ONE transaction deletes reports (DB rows + files in REPORTS_DIR), calculations and results, marks uploads and student marks, students of the class, questions and mappings, assessments, old CP + documents, then saves new CP. GET /classes/{id}/course-policy/replace-impact returns deletion counts; removed CP versioning from T0.8 (no version history, always version=1/is_active=True, removed DELETE /course-policies/{id}); CoursePolicyPanel replaced "Upload New Version" with "Replace course policy", warning modal with counts and typed class name confirmation, extraction progress screen + beforeunload guard, class reset on success; verified with test_t13_replace_cp.py. | | Agent |
| 2026-10-11 | T0.11 | Repo hygiene (fixes B-28): untracked generated files (`backend/output/Attainment_Report.xlsx`, `frontend/tsconfig.tsbuildinfo`); updated `.gitignore` (`backend/output/`, `*.tsbuildinfo`, `frontend/next-env.d.ts`); deleted dead code (`backend/shared/excel_utils.py`, `backend/shared/text_normalizer.py`, `_resolve_question_hierarchy` and tests); annotated `generate_nba_workbook` as unused until T4.4; replaced `print` with module `logging.getLogger(__name__)` outside llm_client.py without logging document text or student data; fixed 4 `react-hooks/set-state-in-effect` ESLint errors (`CourseModal`, `StatCard`, `CustomDatePicker`, `useGreeting`); removed `continue-on-error` from ESLint in `.github/workflows/ci.yml`. | | Antigravity |
| 2026-10-11 | T0.4 | One question set, marks upload & calculation per assessment with atomic replace (fixes B-03, B-04; checks B-06): second plain upload returns 409 Conflict for QP and marks; `POST /questions?replace=true` extracts first, then wipes questions/marks/calc/reports in one transaction; `POST /marks-uploads?replace=true` validates first, then wipes marks/calc/reports (students preserved) in one transaction; `GET .../replace-impact` endpoints return deletion counts; Generate replaces existing calculations in one transaction; results area guides teacher with 'Upload complete — click Generate to calculate attainment'; Alembic migration `e1f893d9a102` safely deduplicates questions/calculations and adds `UNIQUE(assessment_id, question_no)`; workspace UI never re-uploads QP on Generate, warning modal with typed confirmation for QP replace and confirmation for marks replace; verified with `test_t04_replace.py` (all 9 tests passed). | | Antigravity |
| 2026-10-11 | UX-03 | Assessment modals and strict workspace upload order: Add/Edit Assessment modals use the new shared `FormModal` (max-height 90vh, fixed header/footer, scrolling body, full-viewport backdrop via portal); `CustomSelect` and `CustomDatePicker` panels are portalled with fixed positioning and flip upward (`useFloatingPanel`), so they are never clipped; workspace flow is Question Paper "Extract questions" → Student Marks (locked, "Extract questions first") "Extract marks" → "Generate Attainment" shown only after marks are saved; selected files show "Not extracted yet", saved state shows question/student count with "Replace"; removed "Regenerate Report" button and the frontend `regenerate` argument (backend flag untouched). Plan restructured: Phase 3 and Phase 4 moved to the deferred Marks & Attainment track (§6, DEC-30); NEW-08 logged; NBA template target output recorded (DEC-29). `npx tsc --noEmit` and ESLint on changed files clean. | | Agent |
| 2026-10-11 | T0.12 | Auto-create assessment cards from the CP (FEAT-01): after a CP is saved (first upload or replace) one assessment per assessment-scheme component is created in the same transaction — name, type mapped to the allowed types (Class Test/Mid-Term/TEE → question-paper types; Project/Lab/Assignment/Viva/Participation → marks-only types; unknown → closest match, flagged in a note), raw max marks with the scaled value kept separately (e.g. TEE 100 → 50), status `CREATED`, `source = "course_policy"`. "X 1 and 2" components are split into two cards; total rows such as ICA are skipped. Empty/unreadable scheme → nothing created plus a warning. New `POST /classes/{id}/assessments/from-course-policy` for existing classes (skips existing names). Frontend: "From course policy" badge, "Create assessments from course policy" button, created-cards list on the extraction success screens; Final Exam / Assignment / Lab Exam added to the type dropdowns, Assignment and Lab Exam treated as marks-only in the workspace. No migration (metadata stored in `course_policies.raw_extraction`). Verified with `test_t12_auto_assessments.py` (47 backend tests pass), `compileall`, `tsc`, ESLint. | | Agent |
| 2026-10-11 | OPS-02 | One-command dev startup: root `package.json` with `npm run dev` (`scripts/dev.mjs`) and `npm run setup` (`scripts/setup.mjs`), `tree-kill` as the only dependency. `npm run dev` reads optional `.env.dev`, runs preflight checks with one-line fixes (Python, `backend/.env`, `frontend/node_modules`, busy ports with PID and `taskkill` command), warns if Ollama is unreachable but never starts or stops it (DEC-31), starts uvicorn and `next dev` with coloured log prefixes, waits up to 60 s for backend `/docs`, and kills both process trees on Ctrl+C / terminal close / either process exiting. `frontend/next.config.ts` pins Turbopack's root to `frontend/`. README and setup doc gained Quick start and Troubleshooting. Verified: root `npm install`, `node --check`, preflight failure path, `tsc`, `next build`, 47 backend tests; the full start/stop cycle was not run by the agent (servers never exit). | | Agent |
| 2026-10-11 | T0.14 | Cascading deletes; archiving removed (DEC-32): new `services/cascade_delete.py` (`delete_assessment_tree`, `delete_class_tree`, `delete_course_tree`) reusing the T0.4/T0.13 wipe helpers; `DELETE /courses/{id}`, `/classes/{id}`, `/assessments/{id}` delete the whole tree in one transaction (rows in every table, report files, document rows) and roll back fully on error; `GET …/delete-impact` returns the counts. Archive/unarchive endpoints, UI and `archived_at` filters removed; migration `f3a9c4d7b215` (not run) deletes already-archived classes/assessments with their trees and drops the columns. Frontend: one shared delete confirm modal with impact counts and typed-name confirmation. Counts now come from the backend (`CourseRead.class_count`/`draft_class_count`/`student_count`, `GET /dashboard/stats`) and are refetched after every create/delete. NEW-08 extended (question count/IDs mismatch on DM MT-1). Verified with `test_t14_cascade.py` (53 backend tests pass), `compileall`, `tsc`, ESLint. | | Agent |
| 2026-10-11 | T0.15 | Abbreviations, display choice and derived fields (DEC-33): courses and classes have a full name plus a required abbreviation (max 15) and a `display_name` choice ('full' \| 'abbreviation'); Course modal and Add/Edit Class form gained "Full name", "Abbreviation" and "Show on cards"; cards, titles and breadcrumbs show the chosen name with the other as subtitle/tooltip; search matches both. `courses.program` removed (report "Program Name" falls back to the course's department). `classes.year_of_study` is derived from semester on create/update. Assessments created from the course policy are dated with the extraction date. Migration `a7d2e5b91c40` written, **not applied**. Verified: `compileall`, `tsc`, ESLint, 36 backend tests that need no database pass; the 39 database tests wait for the migration (they stop with "Database is at migration f3a9c4d7b215, the code needs a7d2e5b91c40"). | | Agent |
| 2026-10-12 | UX-04 | Readable URLs (DEC-34): `slug` on courses, classes and assessments (from the abbreviation, else the name; unique per parent with -2/-3 suffixes; regenerated on rename) assigned by a `before_flush` hook in `models/slugs.py`; by-slug lookup endpoints for the three levels; frontend links and router pushes built only from slugs (`lib/routes.ts`), pages resolve slugs with `useRouteRecords`, unknown slugs show the shared not-found state, renames replace the URL. Close (×) button: background always visible and static, only the × rotates 90° over 400 ms, reduced motion respected; shared `Modal` shows it without a title bar too. Migration `b4e8f1a6d372` written, **not applied**. Verified: `compileall`, `tsc`, ESLint, 48 backend tests that need no database pass (including slug generation and suffix rules); the 47 database tests — all of `test_ux04_slugs.py`'s persisted cases included — wait for the migration. | | Agent |
| 2026-10-12 | T0.2a | Ollama is optional at startup (fixes B-19; part of Manav's T0.2): removed the startup Ollama check and the code that launched `ollama serve` from `main.py` — nothing in the codebase spawns Ollama (or any process) any more. New `GET /health/llm` returns `{status: ok \| unavailable, model, model_found}` from Ollama's `/api/tags` with a 3 s timeout (`services/llm_health.py`). CP and QP uploads run the same check right before extracting and answer 503 — "AI service is not running. Start Ollama (ollama serve) and try again." or "Model <name> not found in Ollama. Check OLLAMA_MODELS or run: ollama pull <name>." — with nothing saved. `npm run dev` no longer checks for Ollama. Frontend: the class wizard step 2, CP replace and QP extract/replace show the message under "AI service unavailable" with a Retry button. Verified with `test_t02a_llm.py` (107 backend tests pass), `compileall`, `tsc`, ESLint. | | Nidhi / Agent |
| 2026-10-12 | T1.1 | Login and ownership (fixes S-01, S-02, S-10; FEAT-02; DEC-36, DEC-37): Supabase Auth email + password; `current_user` dependency (`backend/auth/`) verifies the access token against the project's JWKS (HS256 only if `SUPABASE_JWT_SECRET` is set) on every `/api/v1` route — 401 without a valid token; health checks stay public; the API-key gate is removed. New `users` table (ADMIN / FACULTY, created on first sign-in) and `courses.owner_id`; every service function takes the acting user (`services/access.py`): FACULTY works only with their own courses and everything under them, anything else is a 404; ADMIN works with everything; course code and slug are unique per owner. `GET /api/v1/me`. Migration `d5c2a8f4e961` (users, owner_id, per-owner unique constraints, RLS on every table) written, **not applied**. Dev seed script `scripts/seed_users.py` (5 users, password from `DEV_SEED_PASSWORD`, refuses `ENV=production`). Frontend: `/login`, `AuthProvider` route guard, bearer token on every request with one refresh-and-retry then sign-out on 401, real name / email / role in Navbar and AccountPanel, working Sign out, cached data dropped on sign-out. Verified: 137 backend tests pass on a throwaway local Postgres whose schema was built from the models (the migration itself was not run; Supabase was unreachable from the dev machine), `compileall`, `tsc`, ESLint (0 errors), `next build`. Not verified: a real sign-in against Supabase and the seed script's Admin API calls. T1.2 shrunk to review status + provenance. | | Agent |
| 2026-10-12 | — | Config cleanup (DEC-38): one root `.env` for backend, frontend and dev scripts, with root `.env.example` as the only committed template. Backend loads it with python-dotenv (`config.py`, `alembic/env.py`, `scripts/seed_users.py`, `scripts/reset_data.py`, `tests/conftest.py`); frontend loads it in `next.config.ts` with `@next/env` (only `NEXT_PUBLIC_*` reaches the browser); `scripts/dev.mjs` / `setup.mjs` read it instead of `.env.dev`, and setup creates it from the template. Existing `backend/.env` values merged into it (`OLLAMA_MODELS` dropped: set in Windows); old env and example files deleted; `.gitignore` ignores `.env` and `.env.*` but not `.env.example`. Verified: `compileall`, `tsc`, `next build` (a marker value in the root `.env` reached the bundle, a backend-only one did not), `node --check`. | | Agent |
| 2026-10-12 | T1.2 | Review status + provenance, reduced scope (no versioning; fixes NEW-09; DEC-37, DEC-39): `course_policies.review_status` / `reviewed_by` / `reviewed_at` and `assessments.qp_review_status` / `qp_reviewed_by` / `qp_reviewed_at` (DRAFT \| APPROVED); new or replaced CP/QP start as DRAFT; `POST /course-policies/{id}/approve` \| `/reopen` and `POST /assessments/{id}/questions/approve` \| `/reopen` (owner or admin, others 404; no gating yet — T2.4). Nullable JSONB `provenance` on COs, POs, PSOs, CO-PO mappings and questions recording the method actually used (`table` / `regex` / `llm`), stored only (`services/provenance.py`). Database errors during CP/QP upload now return 503 "Database unavailable, please try again" instead of the extraction-failed message. Migration `e7b3d9c1a4f2` (applied 2026-10-12). Tests: `backend/tests/test_t12_review.py` (15 tests). Verified (2026-10-12, after the migration was applied): the 13 database tests in the new file now pass along with the 2 that need no database; full suite `python -m pytest backend/tests -q` → 152 passed; `compileall`. Follow-up the same day: the two `/me` tests check id, email, full_name, role and that `created_at` is present instead of an exact dict; the marks file picker accepts `.xlsx` only (the backend already rejected `.xls`). | | Agent |
| 2026-10-12 | UX-07 | Profile page, Help/FAQ page, lucide-only icons, verification badges, colour tokens (DEC-39): `VerificationBadge` (green `BadgeCheck` / grey `BadgeAlert`) with "Mark as verified" / "Reopen" on the Course Policy panel and Question Paper card; brand red is the `--color-primary` token, now `#C8102E`, with every hard-coded red replaced by it; stats / info cards `#334155`; "Active" badge `#172B4D`; "From course policy" badge removed; `/profile` page (name, email, role, member since, change password, sign out) replaces the account modal (`AccountPanel.tsx` deleted; `/me` returns `created_at`); `/help` searchable FAQ; `profile` and `help` are reserved course slugs; T1.6 Admin panel added as TODO. Verified: `tsc --noEmit`, ESLint (0 errors), `next build`; inline `<svg>` left: 1 (the logo); old red hex left: 0. Not verified in a browser. | | Agent |
| 2026-10-12 | T1.3 | Background extraction jobs (DEC-40; covers the rest of T0.2 / B-16): new `jobs` table (migration `a9c4e2f7b618`, written, **not applied**); CP and QP uploads (first and replace) validate, save the PDF to `JOB_TMP_DIR` (default `backend/tmp_jobs`) and answer `202 {job_id}`, 409 while a job for the same class / assessment is queued or running; worker `python -m worker` (`backend/worker/`) claims the oldest queued job with `FOR UPDATE SKIP LOCKED`, runs one at a time, reports steps and a heartbeat, holds no DB session during LLM calls, saves with the existing persist / replace rules in one transaction, deletes the temp file; stale jobs (10 min without heartbeat) re-queued once, then failed; `GET /jobs/{id}`, `GET /classes/{id}/jobs/active`, `GET /assessments/{id}/jobs/active`; `modules/cp` / `modules/qp` gained only an optional `progress` callback; `npm run dev` starts the worker as a third `[worker]` process. Frontend: `useJob` hook (2 s polling), real step lists and elapsed time in the class wizard, CP replace, QP extract and QP replace, the "don't close this tab" guard removed, pages re-attach to an active job on load, "Extracting…" on draft classes. T1.4 dropped (DEC-41); CP review is a full page (DEC-42). Verified: on a throwaway local Postgres (the migration chain applied there, `alembic check` clean) `python -m pytest backend/tests -q` → 176 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`, `node --check scripts/dev.mjs`. Not verified: the project's Supabase database was unreachable from the dev machine, so the tests were not run against it and the migration is not applied there; nothing was checked in a browser, and the worker was never run as a process. | | Agent |
| 2026-10-13 | T1.5 | Append-only audit log (DEC-43): new `audit_log` table (migration `c3f8a1d6e925`, written, **not applied**) with a trigger that rejects UPDATE and DELETE; `services/audit.record` writes one entry in the same transaction as every course / class / assessment create, update and delete, course policy upload and replace, question paper extract and replace, marks upload and replace, verify and reopen, attainment generation and report download (the worker's jobs as the job's owner); changed fields for edits, counts and ids for bulk data, never marks or student names; `course_id` / `class_id` without foreign keys so entries survive deletes; `X-Request-ID` on every response and on each entry; `GET /classes/{id}/audit`, `GET /assessments/{id}/audit`, admin `GET /audit` with filters. Frontend: collapsible "History" timeline on the class page and the assessment workspace. Added the "End-of-phase verification" checklist. Verified: Supabase was unreachable from the dev machine (pooler timed out), so on a throwaway local Postgres (the whole migration chain applied there, `alembic check` clean) `python -m pytest backend/tests -q` → 197 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors). Not verified: against Supabase; in a browser. | | Agent |
| 2026-10-13 | T1.6 | Admin panel (DEC-44): `users.is_active` / `must_change_password` / `last_sign_in_at` (migration `e5b1c7d4a236`, written, **not applied**); Supabase Admin API wrapper `auth/admin_client.py` (service-role key, backend only); ADMIN-only `/api/v1/admin/*` (others 404): list / create / edit / deactivate / reactivate / reset-password / delete users, list and transfer courses; new and reset accounts get a generated temporary password returned once and must change it on first sign-in (`/me` → `must_change_password`, `POST /me/password-changed`); deactivated users get 401 with a valid token; an admin cannot deactivate, delete or demote themself or the last active admin; every admin action is audited without passwords. Frontend: `/admin` with Users, Courses and Activity tabs, "Admin panel" link for admins on the profile page and in the navbar, forced "Set a new password" on `/profile`. Verified: Supabase was unreachable from the dev machine, so on a throwaway local Postgres (the whole migration chain applied there, `alembic check` clean) `python -m pytest backend/tests -q` → 216 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors). Not verified: against Supabase or a real Supabase Auth project (the Admin API is mocked in tests); in a browser. | | Agent |
| 2026-10-13 | T1.6 follow-up | Security: `current_user` answers 403 `PasswordChangeRequiredError` on every `/api/v1` route except `GET /me` and `POST /me/password-changed` while `must_change_password` is true (the frontend redirects that 403 to `/profile`); new `deleted_users` table (migration `f8d3a6b2c417`, written, **not applied**) — an admin delete records the id, a token with that subject gets 401 and the `users` row is never recreated. Tests added to `test_t16_admin.py`. Verified on a throwaway local Postgres (Supabase unreachable): `alembic check` clean, `python -m pytest backend/tests -q` → 219 passed; `tsc --noEmit`, ESLint (0 errors). | | Agent |
| 2026-10-14 | T2.1 | Review / edit / approve APIs (DEC-45–DEC-48): field-level edits of the course policy (details, COs, POs, PSOs, one CO × PO/PSO cell at a time, assessment-scheme items) and of the question paper (add / edit / delete / reorder questions, CO tags limited to the class's CP, optional groups in the new `question_groups` table with 1 ≤ choose_count ≤ members − 1); codes unique (409) and well-formed (422); a CO/PO/PSO still used by a mapping cell or a question tag can't be deleted (409 naming each use); `GET /course-policies/{id}/validate` and `GET /assessments/{id}/questions/validate` from the Phase 2 validation table (QP total = compulsory + best k of each group); approve refused (409 with the list) while errors exist; any edit puts a verified CP / QP back to DRAFT; edited rows get provenance `manual` with the extracted `original_value` kept; every write is one `cp.edit` / `qp.edit` audit entry. No version / If-Match (last save wins). Migration `b9e2d4f7a813` written, **not applied**. T2.4 gained: marks must also be verified; Generate needs verified CP, QP and marks. Verified: on a throwaway local Postgres (whole migration chain applied, `alembic check` clean, downgrade/upgrade of the new revision) `python -m pytest backend/tests -q` → 246 passed (27 new); `compileall`, `tsc --noEmit`, ESLint (0 errors). Not verified: against Supabase; no UI yet (T2.2, T2.3). | | Agent |
| 2026-10-14 | T2.2, UX-08, UX-05 | Course Policy review page (DEC-49) at `/<course>/<class>/course-policy` (`course-policy` reserved as an assessment slug): header with badge and "keep the PDF open" note; tabs Details / COs / POs & PSOs / CO-PO mapping / Assessment scheme with in-place row edits (Save / Cancel, Add, Delete with confirm, the API's 409 / 422 under the row), a click-to-cycle mapping grid saved per click with a strength legend, scheme rows with the backend's read-only type / marks / scaled view (`assessment_scheme_rows`); collapsible validation panel refreshed after every save, items open their tab, counts on the tabs; sticky bar with "Mark as verified" (disabled while errors exist; 409 list shown) / "Reopen"; unsaved-edit guard. Class page panel: "Review course policy" replaces Mark as verified / Reopen. UX-08 (DEC-50, DEC-51): brand red `#B22222`; card gradient 135deg from `color-mix(base, black 40%)` to `--color-card-dark`, `--color-card-dark-end` removed; no `#C8102E` / `#890000` left. UX-05: close × hover is CSS only, `transition: transform 300ms ease-out`, `will-change: transform`, icon only, reduced motion respected. Verified: on a throwaway local Postgres `python -m pytest backend/tests -q` → 248 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build` (new route listed). Not verified: in a browser; against Supabase (migration `b9e2d4f7a813` from T2.1 still to apply). | | Agent |
| 2026-10-14 | T2.2b | CP review follow-up (DEC-52–DEC-56): a verified CP is locked — every CP edit, re-verify, reopen and replace answer 409 "This course policy is verified and locked. Only an admin can unlock it." (replace checked when queued and when the job saves); faculty reopen removed; new admin-only `POST /course-policies/{id}/unlock` (others 404) → DRAFT, audited `cp.unlock`. Review page is now steps Details → COs → POs & PSOs → CO-PO mapping → Assessment scheme with "Looks correct, next" / Back, ✓ on confirmed steps (kept per CP in localStorage), an edit un-confirms its step, "Mark as verified" only on the last step once all are confirmed and error-free, behind a typed-class-name confirm; read-only when verified, admins see Unlock; the PDF and "editing sets it back" notes removed. Class page: verified → the badge links to the page and Replace is hidden. Mapping cells are − n + counters. CP course name / code / abbreviation edits rename the Course in the same transaction (slug follows, `course.update`; a code already used by the owner → 409 on the field); renamed course / class slugs are followed to the same page; every save refreshes the shared data (`DataProvider.refreshCourse`). Bottom bar fixed with matching body padding; close × 200 ms ease-out. No migration. Verified: on a throwaway local Postgres `python -m pytest backend/tests -q` → 252 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. Not verified: in a browser; against Supabase (migration `b9e2d4f7a813` from T2.1 still to apply). | | Agent |
| 2026-10-14 | T2.2c | CP review page fixes from testing (DEC-57–DEC-62): site footer always at bottom (`layout min-h-screen`, `main flex-1`), review step bar is sticky at bottom of main content (`sticky bottom-0 z-20 mt-8`); per-row Save/Cancel and "Save details" removed — edits stay pending and "Looks correct, next" saves all pending edits of that step; CP academic year overrides class academic year on extraction and edit in same transaction (`class.update` audit, notice shown, one "Academic year" field); Abbreviation & Regulation fields removed from Details (course sync covers name and code); mapping help text updated, strength stays 1–3 with out-of-range flagged as blocking check; scheme table dropped Scaled marks column, assessment type editable dropdown, added "ICA" marks-only assessment type and stopped skipping total rows when creating cards, saving scheme syncs matching auto-created cards (or leaves them with a warning if QP/marks exist) and removed the static "does not change cards" note; verify confirmation asks to type "i-verify"; verifying redirects to class dashboard. Migration `c8f1b2d3e4a5` written, **not applied**. Verified: `python -m pytest backend/tests -q` → 256 passed (4 new); `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. | | Agent |
| 2026-10-15 | T2.3 | Question paper review modal (DEC-63–DEC-66): a verified QP is locked — question / CO-tag / order / group edits, re-verify, reopen, delete and replace answer 409 "This question paper is verified and locked. Only an admin can unlock it." (replace checked when queued and when the job saves); faculty reopen removed; new admin-only `POST /assessments/{id}/questions/unlock` (others 404) → DRAFT, audited `qp.unlock`. Workspace QP card: "Review question paper" (ClipboardCheck) opens a ≈90vw × 90vh modal — Questions (number, expandable text, marks, section, indented sub-parts, CO chips from the class's CP, untagged rows amber, add / edit / delete / move up-down) → Optional groups & totals (groups, suggestions from the extracted `choice_group` confirmed by entering k, totals bar compulsory + best k vs max marks); checks panel with per-step counts; Verify on the last step behind the i-verify confirm; verified → badge opens it read-only, Replace hidden, admins can Unlock. Shared `ReviewSteps` / `ReviewConfirmModals` now also used by the CP page; `Modal` size `full`, `titleExtra`, `headerBelow`, Escape closes only the top dialog; `HistoryPanel refreshKey`; `bg-page` token replaces `bg-[#F3F4F6]`. Mock QuestionMappingModal was already gone. New Phase 6 (UX-09 admin layout) placed after Phase 2. No migration. Verified: on a throwaway local Postgres `python -m pytest backend/tests -q` → 258 passed; `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. Not verified: in a browser; against Supabase (migrations `b9e2d4f7a813`, `c8f1b2d3e4a5` still to apply). | | Agent |
| 2026-10-15 | QF-6 | Windows crash during QP extraction (`UnicodeEncodeError` on '\u2212' printing the raw LLM answer to a cp1252 console) and S-07 partly fixed: every `print` of raw LLM answers, prompts and Ollama error bodies in `modules/cp/llm_client.py` and `modules/qp/llm_client.py` replaced by `logger.debug` lines with sizes / status only (`attainx.cp.llm`, `attainx.qp.llm`); no other `print` of document or LLM text in `backend/` (the remaining prints are the CLI scripts `reset_data.py` / `seed_users.py`). `scripts/dev.mjs` runs the backend and worker with `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`. Extraction logic untouched. New `backend/tests/test_qf6_unicode_logging.py` (4 tests: QP and CP parse paths with "−", "≤", "→" in the fake LLM answer on a strict cp1252 `print`; invalid JSON and Ollama 500 log sizes only and print nothing) — all 4 fail on the old clients with the reported error. Verified: on a throwaway local Postgres `python -m pytest backend/tests -q` → 262 passed; `compileall`; `node --check scripts/dev.mjs`. | | Agent |
| 2026-10-15 | T2.3b | QP review fixes from DM MT-1 (DEC-67, DEC-68): CO tags were lost in our save path (exact match against CP codes saved as printed, e.g. "CO-1") — now matched by CO number (`co_keys`); extraction also drops parent headings and their COs (reported to Manav, not changed). Hierarchy read from question numbers on save: missing parents added as `derived` rows (marks = leaf sum), all rows linked; a heading's CO goes to its untagged sub-parts. Parents scored via sub-parts: no CO needed or allowed (`PARENT_AND_SUBPARTS_SCORED` removed), leaves-only totals, attainment gets leaves only. Groups are top-level questions only; new `GET …/question-groups/suggestions` (one top-level suggestion per set). Modal: parents greyed "Scored via sub-parts", top-level-only member picker with checked chips, totals "Compulsory 4 + best 2 of {Q2, Q3, Q4} 6 = 10 marks". No migration. Verified: on a throwaway local Postgres `python -m pytest backend/tests -q` → 271 passed (9 new); `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. Not verified: in a browser, on the real MT-1 PDF, against Supabase. | | Agent |
| 2026-10-15 | T2.4 | Workflow gates, marks verification, unlock clears results (DEC-69–DEC-72): QP extraction / replace needs a verified CP ("Verify the course policy first.", re-checked when the job saves), marks upload / replace a verified QP ("Verify the question paper first."; marks-only: the CP), Generate verified CP + QP + marks (409 with `details.missing`). Marks review status on assessments (migration `d2a7c5e8f914`, **not applied**), `GET …/marks`, `…/marks/validate`, `POST …/marks/approve`, admin `…/marks/unlock` + `…/unlock-impact`; verified marks locked (replace, delete, QP replace). Admin unlock of CP / QP / marks deletes the dependent calculations and reports (counts shown first via new `…/unlock-impact` endpoints, recorded in the audit entry). CP checks accept "CO-1" / "PO 2" and compare codes by type + number; CP review "Looks correct, next" saves, re-checks and is disabled only with errors and nothing pending (and `unconfirm` fixed). Workspace: verification checklist, QP / marks cards locked by the gates with links, marks review modal, Generate tooltip. Manav's backlog gained a P0 section (DM MT-1 extraction problems). Verified: on a throwaway local Postgres (migration chain, `alembic check`, downgrade / upgrade of `d2a7c5e8f914`) `python -m pytest backend/tests -q` → 283 passed (12 new); `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. Not verified: in a browser; against Supabase. | | Agent |
| 2026-10-15 | T2.5 | Manual entry and failed jobs after reload (DEC-73, DEC-74): `jobs.dismissed_at`, `assessments.qp_manual_started_at` (migration `e4c9a2b7d518`, **not applied**); `POST /jobs/{id}/dismiss`; the `/jobs/active` endpoints also return the latest failed, not dismissed job (saving a newer CP / QP dismisses older failures); wizard step 2, CP panel and QP card show a failure with Upload again / Enter manually / Dismiss after a reload; `POST /classes/{id}/course-policy/manual` (empty DRAFT CP from the course and class, activates a draft class, `cp.manual_create`) and `POST /assessments/{id}/questions/start-manual` (verified-CP gate, `qp.manual_create`) open the CP review page / QP review modal; empty tables have "Add …" buttons and the CP checks name missing POs and scheme; replace works for manual drafts. "Copy CP to other divisions" still open (D-9). Verified: on a throwaway local Postgres (migration chain, `alembic check`, downgrade / upgrade of `e4c9a2b7d518`) `python -m pytest backend/tests -q` → 292 passed (9 new); `compileall`, `tsc --noEmit`, ESLint (0 errors), `next build`. Not verified: in a browser; against Supabase. | | Agent |
| 2026-10-15 | T2.6 (scope) | Docs only: T2.6 narrowed to PDF only (DEC-75, decided by Nidhi on the mentor's advice) — OCR and DOCX conversion struck; kept: unreadable / empty PDFs refused with "This PDF has no readable text. Enter it manually.", encrypted PDFs reported, Set A/B papers (D-8), duplicate CO/PO codes (B-25), confidence scores, accuracy check; owner Manav. D-15 answered; B-24 note and §3d DOCX row updated; items added to docs/manav-backlog.md. | | Agent |
| 2026-10-15 | T5.1 | Upload hardening (fixes S-04, S-05; DEC-76–DEC-78): CP/QP require '%PDF-' magic bytes (415 "Only PDF files are accepted."); Marks requires valid zip with 'xl/workbook.xml' (415 "Only .xlsx files are accepted."); file size capped at 20 MB (MAX_UPLOAD_MB=20); .xlsx uncompressed size <= 50 MB (MAX_XLSX_UNCOMPRESSED_MB=50), zip entries <= 1000, compression ratio <= 100:1 (413); PDF page count <= 30 (MAX_PDF_PAGES=30, 413) counted cheaply via pdfplumber/regex; worker fails running jobs exceeding 30 minutes (JOB_TIMEOUT_MINUTES=30) alongside heartbeat with "Extraction took too long. Try again or enter it manually."; synchronous marks parse timed out at 60 s (MARKS_PARSE_TIMEOUT_SECONDS=60) with 422; uploaded filenames sanitized (path parts and control characters stripped, capped at 200 chars) for display only, temporary files named by job UUID; per-user rate limiting (max 10 uploads/min via UPLOADS_PER_MINUTE=10, max 3 active extraction jobs per user via MAX_ACTIVE_JOBS_PER_USER=3) returning 429; frontend file pickers verify .pdf / .xlsx and surface 413/415/422/429 errors; phase ordering updated (T5.1 -> Phase 3/4 Marks & Attainment -> T5.2-T5.4; Phase 6 admin redesign moved to future scope). 14 new tests in test_t51_upload_hardening.py. | | Agent |
| 2026-10-16 | T3.2, T3.3 (T3.1 dropped) | Marks template and strict template upload (DEC-79–DEC-82; D-11 answered; B-12 partly fixed; NEW-08 note): `GET /assessments/{id}/marks-template.xlsx` builds the AttainX template with openpyxl (`modules/marks/marks_template.py`, `services/marks_template_service.py`) — locked header block (exam, course name + code, class name / division / semester / year, total marks), SAP ID | Roll no | Name | one column per leaf question in paper order | Final, locked Max marks and CO rows, optional groups noted ("Q2–Q4: any 2"), 200 blank rows with validation (0..max or AB; SAP ID digits), a locked best-k Final formula, and a very hidden `_meta` sheet signed with HMAC-SHA256 (`TEMPLATE_SIGNING_KEY`, generated by `npm run setup`); marks-only assessments get one Marks column. `POST /assessments/{id}/marks-uploads?dry_run=true|false` accepts only that template (422 for a non-template file, bad signature, another assessment, a template older than the QP's last verification), reports every row problem with its cell, stores blank / 0 / AB distinctly (`student_marks.absent`), keys students by SAP ID within the class (`students.sap_id`, `roll_no`; migration `b7e4c1d9a352`, **not applied**), ignores the file's Final and recomputes it (review grid shows Final and AB); the heuristic parser is off the route. UI: "Download template", "Check file" → preview modal → "Save marks". Fixes in the same task: CO chips in the QP review save at once (optimistic, spinner, ✓, rollback with the error); database connect timeout 5 s, `pool_pre_ping`, pool timeout 10 s, an unreachable database answers 503 "Database unavailable, please try again" and the UI shows it with Retry. Tests: `test_t32_marks_template.py` (20 new); marks tests in t04, t15, t21, t24, t51 moved to the template; full suite 326 passed on a throwaway local Postgres (not the project database). | | Agent |
| 2026-10-16 | T3.4 | Correct marks in the app before verifying (DEC-83, answers D-10; Phase 3 done): `PATCH /assessments/{id}/marks/cells` ({student_id, question_id, value} with a number 0..max, "AB" or null; all or nothing; 422 listing every bad cell), `PATCH /assessments/{id}/students/{student_id}` (roll no, name), `POST /assessments/{id}/marks/students` (add a missing student; SAP ID unique in the class, an existing class student is reused), `DELETE /assessments/{id}/marks/students/{student_id}` (that student's marks here only) — `services/marks_edit_service.py`; owner / admin (others 404), 409 when verified, 409 before any upload; audited `marks.edit` / `marks.student_add` / `marks.student_remove` with counts and ids only. `GET …/marks` adds `final_rule` (Final in grid columns). Review marks: editable grid (`components/review/MarksGridEditor.tsx`): click to edit, Tab / Enter next cell, red inline errors, live Final, edit name / roll no, Add student, remove with confirm, pending edits saved by "Looks correct" then the checks re-run, unsaved-changes warning. No migration. Tests: `test_t34_marks_edit.py` (14 new). | | Agent |
| 2026-10-16 | T4.1 | Attainment engine v2, the DLD template method (DEC-84–DEC-90, answer D-3…D-7; fixes B-11, B-12, B-13): pure `modules/attainment/engine.py` (leaf questions only; attained = mark >= 40% of max, `ATTAINMENT_THRESHOLD = 0.40`; blank and AB not attempts; question % = attained / attempted × 100, none without attempts; assessment CO % = average of its questions' %; class CO % weighted by CP scheme marks, fallback max marks; PO / PSO % = Σ(strength × CO %) / Σ strength; % only, full precision). Generate rewritten on it (`v2-dld`; a legacy whole-question upload or nothing attempted → 422). New `GET /classes/{id}/attainment` (`services/class_attainment_service.py`), computed on read. No TEE / ICA cards from the CP scheme and never counted (replaces DEC-59). Marks-only "COs tested" (`assessment_course_outcomes`, `PATCH /assessments/{id}` `co_ids`), required before Generate. Marks import warnings recomputed after corrections. UI: workspace question / CO % tables, class dashboard Attainment section, COs tested picker on Edit and in the workspace. Migration `c8f2a5e7d914` (question % NULL-able, `assessment_course_outcomes`, data step deleting empty scheme-made TEE / ICA cards; not applied). Tests: `test_t41_attainment.py` (17 new); legacy-parent tests in t04 / t05 and ICA-card tests in t12 / t21 updated to the new rules. | | Agent |
| 2026-10-16 | T4.1b | Fix to T4.1 (DEC-91–DEC-93; DEC-89 superseded for ICA, DEC-90 superseded): every course policy scheme row makes its card(s) as after T2.2c (ICA included) except the term-end exam — `assessment_scheme.is_term_end` (type Final Exam, or named TEE / Term End / End Term / End Sem / Final Exam …); the scheme step shows its marks with "no card". The TEE is left out everywhere: no card (create / edit as one → 422, not offered as a type), no marks template or upload and no Generate (409), never in class attainment; a kept TEE card is hidden from the class list and its slug. Marks-only cards test all the CP's COs by default (`set_default_cos` on creation, on becoming marks-only, and at Generate if none stored; a CO added to the CP joins cards still testing every CO); the "Choose the COs…" gate and the workspace picker are gone, the COs stay editable in Edit assessment (at least one). Class attainment counts every calculated assessment except the TEE. Migration `d4a7e2c9b153` (data only): makes again any scheme ICA card an earlier T4.1 step removed, gives marks-only cards all their CP's COs, deletes TEE cards without a QP or marks and lists those kept; `c8f2a5e7d914` keeps only its schema changes. Tests: `test_t41_attainment.py` (now 21), t12 / t21 back to ICA cards. | | Agent |
| 2026-10-17 | T4.3 | Restored original assessment-scheme → card logic from before T2.2c (`b272b0d`): cards come only from Evaluation Scheme table, TEE and ICA aggregates skipped (`_AGGREGATE_RE`), "ICA" removed from assessment types; completely removed manual CP/QP entry (deleted `POST /classes/{id}/course-policy/manual` and `POST /assessments/{id}/questions/start-manual`, frontend services, and UI buttons across wizard, CP panel, QP card and failed-job banners; `assessments.qp_manual_started_at` left unused); fixed body scroll freeze centrally in shared `Modal.tsx` by syncing `overflow: hidden` to `openDialogs` stack; removed T5.4 deployment and added Demo prep task (DEC-94–DEC-96). | | Agent |
| 2026-10-17 | T4.2 | Class attainment workbook in DLD template format (`backend/modules/report/class_workbook_generator.py` and `services/class_report_service.py`) with 5 sheets and live Excel formulas (COUNT, COUNTIF, INDEX/MATCH, SUMPRODUCT); pycel validation; gate 409 pending list; frontend report generation button with pending tooltip; distinct SAP ID student counts; template protection (`lockStructure`); standardized rejection message; profile width expanded. | | Agent |
| 2026-10-17 | T4.4 (fix) | UI/UX fixes from full-flow test: removed "Show on cards" display_name radio choice from forms, cards always show full name primary / abbreviation secondary (schemas updated, DB columns left unused); Add Class Wizard Step 2 replaced footer "Back" button with header ArrowLeft icon button returning to Step 1; Course Policy is source of truth for course name and code on extraction and verification (auto-updates course name and code, audits course.update, checks per-owner duplicate code warning `duplicate_code_warning`); student counts update dynamically from distinct student SAP IDs on marks upload/replace/edit across class card strength, course page Total Students, and course cards; removed "COs tested" line from AssessmentCard and CosTestedPicker from EditAssessmentModal; Quiz assessments do not auto-tag default CO1 (unprinted CO tags stripped during extraction, note added for Manav regarding qp_parser_ai schema example) and QP review modal displays info banner on Step 1 to map questions; class report Mapping (POs+SOs) grid displays H/M/L with updated legend (Yellow-Low (1), Green-Medium (2), Blue-High (3)) and Assessment Tools(List) simplified to Sr. No., Assessment Tool, Marks. Verified with `test_t44_fixes.py` (5/5 passed), `compileall`, and `tsc --noEmit`. | | Agent |



---

## 8. Future scope (not planned)

*Decision: DEC-76 (decided by Nidhi) — admin panel redesign is future scope; the current admin panel (T1.6) remains in place.*

### Phase 6 — Admin panel (redesign)

- **UX-09 Separate admin layout** · Medium · M · Depends: T1.6 · Status: FUTURE SCOPE
  - [ ] An admin layout of its own (not the teacher layout) with a sidebar
  - [ ] Overview page with counts: faculty, courses, classes, pending verifications (CPs and QPs not verified)
  - [ ] Users, Courses and Activity as pages inside that layout (today's tabs of `/admin`)
  - Done when: an admin works in a dedicated area with a sidebar and sees at a glance what is waiting.
