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

**Order of phases:** Phase 0: stabilize today's flow. Phase 1: user accounts, file storage, background jobs, versioning, audit log. Phase 2: CP/QP review. Phase 3: marks template. Phase 4: calculation engine v2 and reports. Phase 5: hardening, with deployment last.

---

## 2. Next up (in order)

1. **QF-1** Assessments not saving — DONE
2. **QF-2** Class/course/assessment page never shows IDs or invented numbers — DONE
3. **T0.3** Error handling and API contract (fixes NaN%)
4. **T0.1** Reproducible environment — DONE
5. **T0.5** Stop marks import losing data — DONE
6. **T0.9** Retiring the legacy pipeline + fixing S-02/S-03 — DONE
7. **T0.6** Excel report bug fixes — DONE
8. **T0.7** Workspace page refresh / max marks / validation
9. **T0.8** Safe class creation and cascade delete
10. **T0.10** Database schema cleanup (triggers, constraints, migrations)
11. **H-4** Separate dev database (OPS-01)
12. **T0.11** Dead code removal and test harness
13. **T0.4** Question paper versioning and deduplication
14. **QF-3** Class-creation banner and proper loading screen
15. **T0.12** Pre-populate assessment scheme from CP
16. **H-2** Finish the smoke test; log anything new in §3
17. **OPS-02** One-command dev startup
18. **H-1** Commit the merge fix and agree a branch workflow
*(Tasks needing CP/QP extraction to test are grouped last.)*

**In parallel:** collect the §4 decisions (decided by the team (Nidhi, Manav)); T1.1 (login) can start once D-1 and D-2 are answered. Manav owns T0.2, QF-4, QF-5 (see docs/manav-backlog.md).

---

## 3. Bug and issue index

### 3a. Audit bugs — correctness (Audit of 2026-09-30)

| ID | Severity | Tag | Finding | Evidence | Fixed by | Status |
|---|---|---|---|---|---|---|
| B-01 | Critical | R | Marks: rows with a single letter a–h or roman numeral i–v are read as header rows (e.g. "Div" column A/B, student named "A"), so those students **silently disappear**. Test: 3 students with Div = A, A, B → only 1 imported. | [marks_extractor.py:75-81](../backend/modules/marks/marks_extractor.py#L75-L81) | T0.5 | DONE (2026-10-11) |
| B-02 | Critical | R | Any row without a student ID rejects the **whole** upload with "Could not find a student-identifier column". Examples: "Max Marks" row, blank spacer row, a footer. Legacy flow also counts Max Marks row as a student's score. | [marks_upload_service.py:81-90](../backend/services/marks_upload_service.py#L81-L90) | T0.5 | DONE (2026-10-11) |
| B-03 | Critical | C | Every QP upload **adds** a new question set; earlier ones are never removed. Workspace re-uploads QP on every Generate/retry. Which set's CO tags are used is undefined (ordered only by `display_order`). | [question_service.py:83-116](../backend/services/question_service.py#L83-L116), [page.tsx:108](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L108) | T0.4 | TODO |
| B-04 | High | L | Duplicate question sets checked against different CP versions mix CO lookup rows from both, can break FK and return unhandled 500. | [attainment_calc_service.py:84](../backend/services/attainment_calc_service.py#L84), [attainment.py:162](../backend/models/attainment.py#L162) | T0.4 | TODO |
| B-05 | Critical | R | Question IDs don't match between QP and marks: QP "1(a)", "Q.1", "1" never match marks "Q1(a)", "Q1". Marks columns without a leading "Q" ("1", "2(a)") aren't recognized. Two different `normalize_question_id` functions exist. | [marks_normalizer.py](../backend/modules/marks/marks_normalizer.py), [attainment_service.py:36-49](../backend/modules/attainment/attainment_service.py#L36-L49) | T0.5 | DONE (2026-10-11) |
| B-06 | High | C | A whole-question total column (e.g. "Q1" when paper has Q1(a) and Q1(b)) is thrown away at upload. The engine has a fallback for this but it can never run in the saved-data flow. Legacy and saved-data flows give different answers. | [marks_upload_service.py:121-129](../backend/services/marks_upload_service.py#L121-L129) | T0.5 | DONE (2026-10-11) |
| B-07 | Critical | R | FastAPI returns decimal fields as JSON strings ("66.7"), but frontend types them as numbers. `overallAttainmentPercentage` joins strings instead of adding them → **NaN%**. Every decimal field is affected. | [attainment.ts:58](../frontend/services/attainment.ts#L58) | T0.3 | DONE |
| B-08 | High | R | Report Mapping sheet has **no CO/PO/PSO IDs or strengths**; "Program Name" is blank. Generator reads keys `co_id`, `po_id`, `program_name` but CP schema produces `id` and `program`. Report uses raw AI output, not saved DB rows. | [report_generator.py:131](../backend/modules/report/report_generator.py#L131), [:162-175](../backend/modules/report/report_generator.py#L162-L175), [reports.py:38-41](../backend/routes/reports.py#L38-L41) | T0.6 | DONE (2026-10-11) |
| B-09 | High | R | Marks outside 0 to max are accepted and marked valid (99 on a 10-mark question, −3), and they count toward the threshold. | [marks_validator.py](../backend/modules/marks/marks_validator.py) | T0.5 | DONE (2026-10-11) |
| B-10 | Medium | R | Under pandas 3.0, a blank name cell becomes the literal text "nan", so the student is saved with the name "nan". | [marks_parser.py:141-149](../backend/modules/marks/marks_parser.py#L141-L149) | T0.5 | DONE (2026-10-11) |
| B-11 | Medium | C | Threshold is defined twice: `THRESHOLD_PCT = 40` stored on calculation, but hardcoded `0.40` is what's actually used. | [attainment_calc_service.py:61](../backend/services/attainment_calc_service.py#L61), [attainment_service.py:289](../backend/modules/attainment/attainment_service.py#L289) | T4.1 | TODO |
| B-12 | High | C | Optional ("attempt any N of M") questions are extracted as `choice_group` but never used in the calculation. Unattempted optional question entered as 0 counts as a fail. Excluding absent students ("AB") happens implicitly. | [marks_parser.py:63](../backend/modules/marks/marks_parser.py#L63) | T4.1 | TODO |
| B-13 | Low | C | Each question's % is rounded to 1 decimal before CO average, so CO values can't be exactly reproduced by a spreadsheet formula. | attainment_service.py | T4.2 | TODO |
| B-14 | Medium | C | In the report's Question Attainment sheet, a question tagged with several COs appears once per CO. | [report_service.py:52-63](../backend/services/report_service.py#L52-L63) | T0.6 | DONE (2026-10-11) |
| B-15 | Medium | C | Reports are written to a relative `output/reports` path (depends on working directory) on local disk. Every Download click generates and stores a new report. | [report_service.py:29](../backend/services/report_service.py#L29), [DownloadSection.tsx:24](../frontend/components/assessment-workspace/DownloadSection.tsx#L24) | T0.6 | DONE (2026-10-11) |
| B-16 | Critical | C | Upload routes are `async def` but call blocking LLM, pandas and DB code, which stalls the server's single event loop. **The entire API freezes** for every user during each extraction. | [course_policies.py:29-43](../backend/routes/course_policies.py#L29-L43), [questions.py:37](../backend/routes/questions.py#L37), [marks.py:41](../backend/routes/marks.py#L41) | T0.2 | TODO |
| B-17 | High | C | CP and QP routes catch every `Exception` and re-raise as 502 "extraction failed" including raw error text. A missing class (should be 404), ownership mismatch (409), DB integrity error all appear as extraction failures. | [course_policies.py:40-43](../backend/routes/course_policies.py#L40-L43), [questions.py:52-55](../backend/routes/questions.py#L52-L55) | T0.3 | DONE |
| B-18 | High | R | Unexpected 500 errors go out without CORS headers, so the browser shows "Failed to fetch" instead of the error message. | [main.py:91-97](../backend/main.py#L91-L97) | T0.3 | DONE |
| B-19 | High | C | The API refuses to start unless Ollama is running, and it launches `ollama serve` itself. If Ollama isn't ready within 30 s, even plain CRUD endpoints are down. | [main.py:103-141](../backend/main.py#L103-L141) | T0.2 | TODO |
| B-20 | High | C | "Add class" creates the class, then uploads the CP. If extraction fails, the class exists in the DB but not in the UI, and retrying gives a 409. There's no UI to upload a CP for an existing class. | [DataProvider.tsx:295-310](../frontend/components/providers/DataProvider.tsx#L295-L310) | T0.8 | TODO |
| B-21 | High | C | Once any data exists, deletion is impossible. No delete endpoints for questions, course policies, students, calculations or reports; DB blocks deleting parents with children, so every class/assessment with an upload returns 409. | [assessment_service.py:70-81](../backend/services/assessment_service.py#L70-L81) | T0.8 | TODO |
| B-22 | Medium | C | Updating a course or class ignores `null`, so optional fields can't be cleared. `AssessmentUpdate.status` accepts any string. No length, non-negative or academic-year format checks. | [course_service.py:48-52](../backend/services/course_service.py#L48-L52), [assessment.py:21](../backend/schemas/assessment.py#L21) | T0.3 | DONE |
| B-23 | High | C | `requests` is missing from requirements. `.xls` files need `xlrd` which is neither listed nor installed (fail with "No sheets found"). No dependency versions pinned; pandas 3.0 upgrade caused B-10. | [requirements.txt](../backend/requirements.txt) | T0.1 | DONE |
| B-24 | High | C | PDF extractors swallow every error. Encrypted, corrupt or scanned PDFs produce empty text, but the LLM is still called on it (fabrication risk). No OCR. | [cp_extractor.py:20](../backend/modules/cp/cp_extractor.py#L20), [pdf_utils.py:18](../backend/shared/pdf_utils.py#L18) | T2.6 | TODO |
| B-25 | Medium | C | CP validator doesn't catch duplicate CO or PO codes. The DB then rejects the insert, which shows up as a 502 because of B-17. | [cp_validator.py](../backend/modules/cp/cp_validator.py) | T2.6 | TODO |
| B-26 | High | C | Workspace page: results lost on refresh even though they're saved; "Students" shows first question's count; max marks falls back to invented 100; QP/marks validation results never shown. | [page.tsx:228](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L228), [:309](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L309) | T0.7 | TODO |
| B-27 | Medium | C | The most recent CP is used automatically, even when it's still marked as needing review. | [page.tsx:93-94](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L93-L94) | T0.7 | TODO |
| B-28 | Low | C | Dead/half-built code: `_resolve_question_hierarchy` never called (wrongly groups "Q10(a)" under "Q1"); `generate_nba_workbook` never called; `shared/excel_utils.py` and `shared/text_normalizer.py` unused; duplicate `llm_client.py`. | [qp_parser_ai.py:143](../backend/modules/qp/qp_parser_ai.py#L143) | T0.11 | TODO |

### 3b. Audit security issues (Audit of 2026-09-30)

| ID | Severity | Tag | Finding | Fixed by | Status |
|---|---|---|---|---|---|
| S-01 | Critical | C | No login and no permission checks. Every course, class, student and mark can be read and changed by anyone who can reach the API. | T1.1 | TODO |
| S-02 | High | C | The optional API key is set as `NEXT_PUBLIC_API_KEY`, which Next.js bakes into browser JavaScript (public). Also compared with a non-constant-time check. Evidence: [main.py:49-57](../backend/main.py#L49-L57), [apiClient.ts:8](../frontend/services/apiClient.ts#L8) | T0.9 | DONE (2026-10-11) (partly; full fix in T1.1) |
| S-03 | High | C | Legacy `/extract`, `/attainment`, `/attainment/report` routes skip the API key. `/attainment` writes one shared report file; `/attainment/report` serves it to anyone (data leak). These routes also trigger unlimited LLM work. Evidence: [main.py:170-275](../backend/main.py#L170-L275) | T0.9 | DONE (2026-10-11) |
| S-04 | High | C | No rate limits or concurrency caps on LLM work. Together with B-16, a handful of uploads can take the service down. | T5.1 | TODO |
| S-05 | Medium | C/L | File checks look only at the extension. 20 MB limit applies to compressed upload; a small `.xlsx` can expand far larger (zip bomb). Untrusted PDFs and spreadsheets parsed inside the API process with no timeouts. | T5.1 | TODO |
| S-06 | Medium | C | Internal error text is sent to users (B-17). | T0.3 | DONE |
| S-07 | Medium | C | Raw LLM responses and Ollama error bodies are `print`ed, so document content ends up in logs. No structured logging and no request IDs. Evidence: [llm_client.py:87-104](../backend/modules/cp/llm_client.py#L87-L104) | T5.4 | TODO |
| S-08 | Low | L | Text inside an uploaded document could try to steer the extraction (prompt injection). Damage is limited because output is just data, and human review mitigates it further. | T2.1 | TODO |
| S-09 | Medium | C | Student personal data (IDs, names, marks) has no access control, no audit log and no retention policy. Generated reports sit on disk with no authentication. | T5.2 | TODO |
| S-10 | Medium | L | Check whether Row Level Security is enabled on Supabase tables. If a Supabase public key is ever used from the frontend, tables without RLS would be exposed. | T1.1 | TODO |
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
| UX-01 | Medium | No warning that class creation takes minutes; users may close the page mid-extraction. | QF-3 | TODO |
| UX-02 | Low | Loading screen is too plain and gives no sense of progress. | QF-3 | TODO |
| FEAT-01 | Medium | Assessment components in the CP (e.g. Class Test 1/2, Project, Lab, Lab Exam + Viva, TEE) should automatically become assessment cards with their marks. The scheme is already extracted into `course_policies.assessment_scheme` but unused. | T0.12 | TODO |
| FEAT-02 | Medium | Dev seed users for testing login (see T1.1). | T1.1 | TODO |
| OPS-01 | Medium | Development and testing currently hit the Supabase **production** branch. Create a separate dev project/branch before any real data is entered. | H-4 | TODO |
| OPS-02 | Medium | No single command to start the dev stack; Ollama model location differs per machine | OPS-02 | TODO |

### 3d. Broken or incomplete features (Audit of 2026-09-30)

| Feature | State | Evidence | Fixed by |
|---|---|---|---|
| Human review of CP/QP | Not built. The "needs review" status is set but never used. | [course_policy_service.py:81](../backend/services/course_policy_service.py#L81), [qp_schema.py:19](../backend/modules/qp/qp_schema.py#L19) | T2.1 |
| Quiz "Map Questions" dialog | Mock data: fixed questions 1–12 × CO1–6, claims they were extracted from the QP. Mapping never sent anywhere but still blocks Generate. | [QuestionMappingModal.tsx:15-16](../frontend/components/assessment-workspace/templates/QuestionMappingModal.tsx#L15-L16) | T2.3 |
| Class dashboard CO/PO charts | Hardcoded numbers shown as if real | [ChartsSection.tsx:14-29](../frontend/components/class-dashboard/ChartsSection.tsx#L14-L29) | T4.5 |
| PO/PSO attainment | Not computed anywhere | attainment modules | T4.2 |
| Rollups across assessments | Not built. CP's assessment-scheme weightings extracted but unused. | course_policies.assessment_scheme | T4.5 |
| Marks-only assessments (Project, etc.) | Always fail with "no questions" | workspace page | D-6 / T4.1 |
| Viewing, history and re-upload of a CP | Backend supports it; no UI, no way to upload CP for an existing class (B-20) | services/classes.ts | T0.8 |
| Student roster | Created only as side effect of marks upload. No UI, no create/edit/delete API. | student_service.py | T3.1 |
| History of marks uploads, calculations and reports | Backend supports it; no UI | routes | T4.4 |
| Original uploaded files | `storage_path` is never set; can't review source or re-run extraction | services | T1.4 |
| `template_version`, `file_hash`, `parent_question_id` | Database columns that are never written | services | T1.2 |
| NBA 12-sheet workbook | Builder exists but is never called. References template file not in repo. | [report_generator.py:606](../backend/modules/report/report_generator.py#L606) | T4.4 |
| Average marks per question | Missing; table column shows "—" | WorkspaceTablesSection.tsx | T4.2 |
| Profile, sign-out, help | Buttons that only change local UI state | AccountPanel.tsx | T1.1 |
| DOCX papers; multi-set papers | Sample files include both but pipeline only accepts PDFs and assumes a single set | [questions.py:43](../backend/routes/questions.py#L43) | T2.6 |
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

**H-4 Separate dev database (OPS-01)** · Medium · S · Owner: TBD · Status: TODO
- [ ] Create a Supabase dev project or branch; run `alembic upgrade head` on it
- [ ] Point local `backend/.env` at dev; keep the production URL out of local env files

**OPS-02 One-command dev startup** · Medium · S · Owner: TBD · Status: TODO
- [ ] Provide single-command startup script/runner for backend, frontend, and environment check
- [ ] Handle machine-specific Ollama model paths and configurations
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

**QF-3 Class-creation banner and loading screen (UX-01, UX-02)** · Medium · S · Owner: Nidhi · Status: TODO
- [ ] While the CP is being extracted, show a persistent banner: creating a class takes a few minutes, keep this page open
- [ ] Warn on tab close / navigation during extraction (`beforeunload`)
- [ ] A proper loading screen: branded, with the expected steps (reading PDF → course details → COs → POs → mapping → assessment scheme) and elapsed time
- Note: real step-by-step progress needs background jobs (T1.3); until then show the steps as an animated sequence, not fake percentages.
- Done when: a user can't miss that extraction is running and roughly how long it takes.

**QF-4 Faster CP extraction (NEW-06, NEW-07)** · High · M · Owner: Manav · Status: TODO
Details and progress: docs/manav-backlog.md

**QF-5 CO-PO mapping accuracy (NEW-04, NEW-05)** · High · S · Owner: Manav · Status: TODO
Details and progress: docs/manav-backlog.md

### Phase 0 — Stabilize (today's flow gives correct numbers or fails loudly)

**T0.2 Non-blocking extraction; Ollama optional at startup** · Critical · S · Owner: Manav · Status: TODO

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

**T0.4 One question set per assessment** · Critical · M · Owner: TBD · Status: TODO

*Fixes B-03, B-04. Depends: T0.3.*
- [ ] Second QP upload → 409 when questions already exist
- [ ] `DELETE /assessments/{id}/questions`, blocked (with a clear reason) when marks or calculations use them
- [ ] Workspace uploads the QP once, shows saved questions, has "Replace question paper"
- [ ] Migration: remove duplicates safely (D-17), then `UNIQUE(assessment_id, question_no)`
- [ ] Check T0.5's B-06 fix (it creates a parent Question row for whole-question marks columns) doesn't duplicate questions or double-count marks
- **Files:** `services/question_service.py`, `routes/questions.py`, new Alembic revision, the workspace page
- **Risks:** Supabase may already hold duplicate sets that marks refer to; migration must keep the referenced set and report conflicts, never delete blindly.
- Done when: the database makes duplicate question numbers within an assessment impossible.

**T0.9 Lock down legacy endpoints and API key** · High · S · Owner: TBD · Status: DONE (2026-10-11)

*Fixes S-02, S-03.*
- [x] Legacy routes behind `ENABLE_LEGACY_ROUTES` (default off) or deleted (D-16)
- [x] `hmac.compare_digest` for the API key; document that `NEXT_PUBLIC_*` is public
- **Files:** `main.py`, `.env.example`
- Done when: no unauthenticated route triggers LLM work or serves report files.

**T0.10 Test harness and CI** · High · M · Owner: TBD · Status: TODO

*Depends: T0.1.*
- [ ] `backend/tests/` with pytest, Postgres test container, data factories, fake LLM provider
- [ ] Recorded LLM responses for sample documents
- [ ] GitHub Actions: pytest, `alembic upgrade head` + `alembic check`, `tsc`, ESLint, `next build`, conflict-marker check
- [ ] Regression tests for B-01…B-10
- **Files:** `backend/tests/**`, `.github/workflows/ci.yml`, `docker-compose.test.yml`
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

**T0.7 Stop showing fake data** · High · M · Owner: TBD · Status: IN PROGRESS (API wiring done)

*Fixes B-26, B-27. Depends: T0.3, T0.4.*
- [x] Frontend uses the real API
- [ ] Empty state on class CO/PO charts instead of hardcoded bars
- [ ] Remove the mock Quiz "Map Questions" dialog; show real questions and CO tags read-only
- [ ] Load latest calculation and questions on page open (results survive refresh)
- [ ] Show QP/marks validation warnings; real student count; CP version + status; no invented max marks
- **Files:** `ChartsSection.tsx`, `QuizAssessmentTemplate.tsx`, `QuestionMappingModal.tsx`, workspace page, `StatisticsSection.tsx`
- Done when: every number on screen comes from the API, and refreshing keeps the results.

**T0.8 Class, CP and delete lifecycle** · High · M · Owner: TBD · Status: TODO

*Fixes B-20, B-21. Depends: T0.3.*
- [ ] "Add class" only creates the class (B-20)
- [ ] Course Policy panel on the class page: upload, re-upload, status, history
- [ ] Delete for unused CPs, calculations, reports; archive classes and assessments (B-21) — add `archived_at`; all queries must filter out archived rows
- [ ] Confirm archiving by having the user type the assessment's name
- **Files:** `DataProvider.tsx`, `AddClassModal.tsx`, the class page, `services/*`, `routes/*`, a migration
- Done when: any mistaken upload can be removed or replaced from the UI.

**T0.12 Auto-create assessment cards from the CP (FEAT-01)** · Medium · M · Owner: TBD · Status: TODO · Depends: T0.8, QF-1
- [ ] After CP extraction, create one assessment per scheme component (name, type, max marks, scaled marks if any) as editable drafts
- [ ] Store the CP's assessment→CO table (e.g. MPMC §4.4) on each card for later use (D-6)
- [ ] Don't create duplicates when the CP is re-uploaded; show which cards came from the CP
- [ ] Teacher can edit or delete any auto-created card
- Done when: uploading the MPMC CP produces Class Test 1 (10), Class Test 2 (10), Project (15), Lab (10), Lab Exam + Viva (5) and TEE (100 → 50) cards.

**T0.11 Repo hygiene** · Low · S · Owner: TBD · Status: TODO

*Fixes B-28. Depends: T0.10.*
- [ ] Remove committed generated files (`backend/output/Attainment_Report.xlsx`, `frontend/tsconfig.tsbuildinfo`)
- [ ] Delete unused `shared/*` helpers; wire up or delete `_resolve_question_hierarchy`
- [ ] Merge the two `llm_client.py` copies (URL, model, context configurable)
- [ ] `print` → logging; fix ESLint errors; update module docs
- Done when: lint is clean and no unused modules remain.

### Phase 1 — Foundations

**T1.1 Login and ownership (+ FEAT-02)** · Critical · L · Depends: D-1, D-2 · Status: TODO

*Fixes S-01, S-02, S-10.*

**Design (Audit §13):** Supabase Auth (email or institution Google). FastAPI verifies the JWT (issuer, audience, expiry) against Supabase's JWKS in a `current_user` dependency. Roles: ADMIN (users and institution settings), COORDINATOR (program settings; can approve and view all classes in program), FACULTY (their own courses and classes), VIEWER (read-only, e.g. auditors). Either `class_members` (OWNER, EDITOR, VIEWER) or a single `courses.owner_id`, depending on D-1. Every service function receives the acting user and checks their scope. Return 404 for resources outside the user's scope so IDs can't be probed. Keep everything server-side; never use `NEXT_PUBLIC_*` for secrets.

- [ ] Supabase Auth; FastAPI verifies the JWT (JWKS) in a `current_user` dependency
- [ ] `users` table with roles ADMIN / COORDINATOR / FACULTY; ownership per D-1
- [ ] Every service checks the acting user's scope
- [ ] Login page, Next.js route guard, real profile and sign-out; remove the API key
- [ ] Dev-only seed script with 5 users (dev password set in the seed script only, never in production):

| Name | Email | Role |
|---|---|---|
| Admin User | admin@attainx.test | ADMIN |
| Priya Sharma | priya.coordinator@attainx.test | COORDINATOR |
| Rahul Mehta | rahul.faculty@attainx.test | FACULTY |
| Ananya Iyer | ananya.faculty@attainx.test | FACULTY |
| Karan Desai | karan.faculty@attainx.test | FACULTY |

- **Files:** new `backend/auth/`, all routes and services, `DataProvider.tsx` (becomes an auth provider), `apiClient.ts`, `frontend/middleware.ts`, `AccountPanel.tsx`
- **Risks:** touches every endpoint; roll out behind a flag and create the first admin with a CLI command.
- [ ] Tests: a permissions test for every endpoint × {anonymous, owner, other faculty, coordinator, admin}
- Done when: anonymous requests get 401 and out-of-scope requests get 403 or 404.

**T1.2 Versioned artifacts and provenance** · Critical · L · Depends: T0.4, T0.10 · Status: TODO

*Evidence:* no draft or approved states; RESTRICT FKs `fk_student_marks_question_assessment` and `fk_question_attainment_question_co_mapping` block editing questions and COs once used; calculations don't record which CP or QP they used.

- [ ] CP lifecycle columns (DRAFT / APPROVED / SUPERSEDED), partial unique index (only one APPROVED per class); `question_sets` table, unique `(set, question_no)`
- [ ] `provenance` JSONB + `edited_by` / `edited_at` on extracted rows
- [ ] Calculations pin CP + question-set versions and store an input hash; back-fill existing data as DRAFT
- **Copy-on-write versioning:** editing an APPROVED item creates a new DRAFT; old version stays referenced by old calculations. Works *with* RESTRICT FKs.
- **Files:** `models/*`, new migrations, `services/*`
- **Risks:** ownership FK chain must extend to `question_sets`; order the migration by hand as in `7edff4725479`; dry-run back-fill on a copy of Supabase data first.
- Done when: every calculation points to exact approved CP and question-set versions.

**T1.3 Background extraction jobs** · High · L · Depends: T0.2, T1.4 · Status: TODO

- [ ] `jobs` table + `python -m worker` (`FOR UPDATE SKIP LOCKED`, heartbeats, retries with backoff)
- [ ] Uploads return `202 {job_id}`; `GET /jobs/{id}` with step-by-step progress and user-safe error
- [ ] Frontend `useJob` hook; QF-3's loading screen switches to real progress
- [ ] `ExtractionProvider` interface that records which model and prompt version ran
- **Files:** `backend/worker/`, `models/job.py`, `routes/jobs.py`, upload routes, frontend hook
- **Risks:** GPU memory allows one job at a time; very long CPs may need splitting.
- Done when: uploads return in under a second and the UI shows live progress.

**T1.4 Source file storage** · High · M · Depends: T1.1 · Status: TODO
- [ ] Private Supabase bucket; `documents.storage_path` and `uploaded_by` always set
- [ ] Signed-URL endpoint for the PDF viewer
- [ ] Warning when an identical file (SHA-256) was already uploaded
- [ ] Reports move into storage too; use a local-filesystem adapter for development
- Done when: every approved artifact links to its original file.

**T1.5 Audit log** · High · M · Depends: T1.1 · Status: TODO
- [ ] Append-only `audit_log`, written in same transaction through a service helper, with before/after JSON, reason and request ID
- [ ] Read endpoints per entity
- [ ] Database grants forbid UPDATE and DELETE on the table
- Done when: the full history of any CO, question, mark or approval can be displayed.

### Phase 2 — Human review of CP/QP

**Design (Audit §8):**

Workflow: Upload → file stored, job queued, UI shows progress → Extraction saves result as **DRAFT** (each field records method: table, regex, LLM, page, source text, confidence) → Review (everything editable, drafts autosave, validation runs continuously) → Decision: **Approve** (only with zero blocking errors; each warning needs a note) or **Reject** (needs a reason; offers re-extract, enter manually, or different file) → After approval: version is locked; changes go through "Create revision" which makes new DRAFT; approving it marks old version SUPERSEDED.

*CP review screen:* PDF viewer (pdf.js) on the left jumping to source page when a field's source badge is clicked. Right tabs: Metadata, COs (code, description, order), POs and PSOs, CO×PO/PSO grid (each cell –/1/2/3 color-coded, with bulk fill for row/column), Assessment scheme. Every field has a source badge (Table p.4, AI, Regex, "Edited by X"), original value on hover, "Reset to extracted", and a diff from previous version.

*QP review screen:* Question table with question number, text (expandable), marks, section, parent/child indentation, optional-question group ("attempt k of n"), CO multi-select limited to approved CP, optional Bloom's level. Row actions: add, split, merge, delete, reorder, assign CO to several selected rows. Totals bar: compulsory marks plus best k from each optional group, compared with assessment's total marks. Rows without a CO are highlighted.

*Validation rules:*

| Scope | Blocking | Warning (needs a note) |
|---|---|---|
| CP | At least one CO; CO/PO/PSO codes unique and well-formed; every CO has a description; strengths 1–3; every mapping points to an existing CO/PO/PSO | A CO with no PO mapping; PO list isn't PO1–PO12; extracted course code differs from Course.code; no PSOs |
| QP | At least one question; question numbers unique; marks above 0; every scorable question has at least one CO from approved CP; a parent and sub-parts not both scorable; optional group has k-of-n rule | Total marks differ from assessment's total (can be overridden); marks in non-0.5 steps; one CO holds >60% of marks |

- **T2.1 Review / edit / approve APIs** · Critical · L · Depends: T1.2, T1.5 · Status: TODO
  - [ ] Field-level create/update/delete for CP metadata, COs, POs, PSOs, the mapping grid and assessment scheme
  - [ ] Question create/update/delete, bulk edit and reorder
  - [ ] `validate`, `approve`, `reject` and `revise` actions
  - [ ] Conflict detection via a `version` column and `If-Match`
  - [ ] Every write is audited
  - **Files:** `routes/course_policies.py`, new `routes/question_sets.py`, services and schemas
  - Done when: every extracted field can be edited through the API, and approval is impossible while blocking errors exist.

- **T2.2 CP review screen** (PDF beside editable tabs, validation panel, history) · High · L · Depends: T2.1, T1.4 · Status: TODO
  - **Files:** new route `/[courseSlug]/[classSlug]/course-policy/[policyId]`, components in `components/review/`
  - Done when: a teacher can fix any extracted value and approve without leaving the page.

- **T2.3 QP review screen** (replaces the mock dialog) · High · L · Depends: T2.1 · Status: TODO
  - Done when: calculation is blocked until the question set is approved, and the mock dialog is deleted.

- **T2.4 Workflow gates** (nothing calculated from unreviewed data) · Critical · M · Depends: T2.1 · Status: TODO
  - [ ] QP extraction needs an APPROVED CP
  - [ ] Downloading the marks template needs an APPROVED question set
  - [ ] Calculating needs both, plus committed marks
  - [ ] A revised CP marks question sets built on it as "needs re-approval"; existing calculations as "based on a superseded version"
  - Done when: no calculation can use unreviewed data.

- **T2.5 Manual entry, revisions, copy CP to other divisions** · Medium · M · Depends: T2.1, D-9 · Status: TODO
  - [ ] "Enter manually" when extraction fails or is rejected
  - [ ] "Create revision" from an APPROVED version
  - [ ] "Copy approved CP to other divisions" of the same course and year
  - Done when: a class can always be completed even if the AI fails.

- **T2.6 More robust extraction** (OCR, DOCX, multi-set papers, confidence scores, accuracy benchmark) · Medium · L · Depends: T1.3 · Status: TODO

  *Fixes B-24, B-25.*
  - [ ] Detect scanned or empty PDFs and fall back to OCR (`ocrmypdf` / Tesseract), or fail with "scanned PDF — enter manually"
  - [ ] Report encrypted PDFs clearly
  - [ ] Convert DOCX files (LibreOffice headless or `python-docx`)
  - [ ] Detect "Set A/B" papers and handle them as decided in D-8
  - [ ] Check for duplicate CO/PO codes (B-25)
  - [ ] Record a confidence score per field
  - [ ] Measure accuracy against approved documents

### Phase 3 — Standard marks template

**Design (Audit §9):**

*Template layout:* `AttainX_<CourseCode>_<Class>_<Assessment>_QSv<n>.xlsx` — Sheet `Instructions` (locked, steps, meaning of blank vs AB vs 0, decimal steps, how optional questions work, "don't insert or remove columns"), Sheet `Marks` (Row 1: assessment details locked; Row 2: question labels matching approved numbers; Row 3: CO tags; Row 4: max marks; Row 5: optional-group labels; Rows 6+: Student ID and Name pre-filled from roster locked, Status dropdown P/AB, one marks column per question, Total column formula locked; each marks cell accepts only 0 to max), Sheet `_meta` (very hidden: template ID, assessment ID, question set ID and version, question UUIDs in column order, generation time, HMAC signature).

*Upload checks (all reported together):* file must be `.xlsx` within size limits; `_meta` sheet present and signature valid; template belongs to this assessment; question-set version is the current approved one; header rows unchanged; student ID present/unique/on roster; status value valid; cell must be number/blank/AB; between 0 and question's max; allowed step (configurable); optional group attempted count ≤ k; completeness.

*Blank vs 0 vs AB:* blank = not attempted (excluded for optional questions); 0 = attempted, scored zero; AB = absent (policy for absent students set in D-3).

- **T3.1 Student roster** · High · M · Depends: T1.1, D-11 · Status: TODO
  - [ ] Roster page with add, edit and deactivate
  - [ ] Roster import template (ID, name, optional email, status); student-ID format set per institution (D-11)
  - Done when: the marks template can be pre-filled with the class roster.

- **T3.2 Template generator** · High · M · Depends: T2.4, T3.1 · Status: TODO
  - [ ] `GET /question-sets/{id}/marks-template.xlsx` with locked headers, CO row, max-marks row, per-cell validation, roster pre-filled, hidden signed metadata sheet
  - Done when: the template's columns exactly match the approved question set.

- **T3.3 Template validator + dry-run import** · Critical · L · Depends: T3.2 · Status: TODO
  - [ ] Apply §9 rules and collect every error instead of stopping at the first
  - [ ] `POST …/marks-uploads?dry_run=true` returns preview plus errors with cell references
  - [ ] Committing writes everything in one transaction, stores the file, records template version, question set and file hash
  - [ ] Offer download of workbook with problem cells highlighted
  - [ ] Reject non-template files with "download the template" guidance
  - [ ] Take the heuristic parser off the main path; keep only as admin "convert legacy sheet" helper
  - Done when: a bad file is rejected with per-cell messages, and a good one imports exactly.

- **T3.4 Marks review and correction** · Medium · M · Depends: T3.3, T1.5, D-10 · Status: TODO
  - [ ] Marks grid (students × questions) with an absent flag
  - [ ] Allow cell edits with a reason (audited), per D-10 decision
  - [ ] Calculations based on edited marks flagged as out of date
  - Done when: a teacher can view and correct any mark with a traceable reason.

### Phase 4 — Attainment engine v2 and reports

**Design (Audit §10):**

*Attainment workbook sheets (formulas are live):* Cover (course/class/year, assessment, CP and QP versions with approver/date, marks file name and hash, engine version, input hash, generator), Config (threshold %, level bands, absent/optional-question/multi-CO policies, CO→PO method, weights), COs & Mapping (CO/PO/PSO descriptions, CO×PO/PSO strength grid 1–3 color-coded), Question Paper (question, text, max marks, section, optional group, COs), QMap (question × CO matrix of 1s and 0s), Raw Marks (students × questions as imported with status), Question Analysis (threshold, attempted, passed, %, average), CO Attainment (%, level, target met), PO/PSO Attainment (strength-weighted CO level), Course rollup (class reports only: assessment weights, combined direct CO attainment, indirect, final CO and PO values), Audit (warnings, excluded questions/students with reasons, overrides with who/why, review and approval log).

*Checking the formulas:* openpyxl writes formulas but not computed values. CI recalculates each workbook in LibreOffice headless and checks that every formula result matches the engine within 0.01. The engine is the source of truth for the UI; the workbook is the source for auditors.

- **T4.1 Attainment settings** · High · M · Status: BLOCKED (D-3…D-7)

  *Fixes B-11, B-12.*
  - [ ] `attainment_configs` table (institution → program → course → class hierarchy) holding: threshold %; level bands; absent policy (exclude or count as zero); optional-question policy (attempted only, or best k); multi-CO policy (full weight to each CO, or split); rounding; CO→PO method; direct/indirect weights; assessment weights seeded from CP's assessment scheme
  - [ ] Settings screen for coordinators
  - [ ] Every calculation stores a snapshot of the settings
  - Done when: no attainment constant remains in code.

- **T4.2 Calculation engine v2** · High · L · Depends: T4.1, T3.3 · Status: TODO
  - [ ] Pure functions using exact decimal arithmetic; rounding only for display (fixes B-13)
  - [ ] Handles optional questions and absent students (fixes B-12)
  - [ ] Adds per-question average marks, CO % and level, and PO/PSO attainment via mapping strengths
  - [ ] Adds class-level rollup across assessments
  - [ ] A failed run saved as FAILED with a reason instead of returning 500
  - [ ] Records engine version and input hash; re-run check
  - **Files:** new `modules/attainment/engine.py`, `services/attainment_calc_service.py`
  - [ ] Tests: hand-calculated examples; property tests (results stay 0–100, reordering students doesn't change them, raising a mark never lowers them); matches v1 wherever policies are the same
  - Done when: same inputs always give same outputs, and every value can be traced to its inputs.

- **T4.3 Formula-based attainment workbook** · High · L · Depends: T4.2 · Status: TODO
  - [ ] §10 sheets with live formulas, a question×CO matrix, settings sheet and audit sheet
  - [ ] CI recalculates in LibreOffice headless and compares with engine results
  - Done when: an auditor can change one mark in the workbook and see CO and PO values update consistently.

- **T4.4 Report workflow** · Medium · M · Depends: T4.3, T1.3, T1.4 · Status: TODO
  - [ ] Report types: per-assessment attainment, class/course final, NBA data-collection workbook filled from real roster and marks data (needs template file, D-12)
  - [ ] Reports generated in background, stored, versioned, listed with download history
  - [ ] "Regenerate" creates a new version
  - Done when: reports are listed per calculation and class with who generated them and when; downloads use signed URLs.

- **T4.5 Real class/course dashboards** · Medium · L · Depends: T4.2 · Status: TODO
  - [ ] `GET /classes/{id}/attainment-summary` returns CO and PO values per assessment and combined
  - [ ] Add a course overview; replace the empty-state charts
  - [ ] Dashboard summary endpoint (fixes the N+1 loading): `GET /api/v1/courses?include=class_count,student_count` or `GET /api/v1/dashboard`
  - Done when: the class charts show real values, each linking to the calculations behind it.

- **T4.6 Calculation trace screen** · Medium · M · Depends: T4.2 · Status: TODO
  - [ ] Click a CO to see the questions that feed it
  - [ ] Click a question to see its counts, threshold and the student list
  - [ ] Show the settings, versions and warnings used; allow comparing two calculations
  - Done when: every displayed % can be traced to raw marks in three clicks or fewer.

### Phase 5 — Hardening

**Design (Audit §13–14):**

*Security:* check file signatures not just extensions; cap uncompressed size of `.xlsx` (inspect zip entries) and PDF page count; parse inside worker with time and memory limits; sanitize filenames; rate-limit uploads and jobs per user. Web security: CSP, HSTS, `X-Content-Type-Options`, strict production CORS origins, cookies `SameSite`. Supply chain: pinned dependencies, Dependabot, `pip-audit` and `npm audit` blocking on high severity.

*Deployment:* Web app on Vercel or Node container; API container running uvicorn/gunicorn with no GPU; Worker container on GPU host next to Ollama handling one job at a time; Postgres on Supabase with point-in-time recovery; Files on Supabase Storage; Staging and production environments. CI builds images; migrations run as their own step before new version starts; Alembic migrations written to be backward-compatible (expand, then contract). Health: `/health/live`, `/health/ready` (checking DB, storage and LLM separately), queue depth and age of oldest job. Monitoring: JSON logs with request and job IDs and no document or personal text; Sentry for both frontend and backend. Metrics: extraction time and failure rate, how often reviewers correct each field, template rejection reasons, calculation failures, p95 latency.

- **T5.1 Upload hardening** · Medium · M · Status: TODO

  *Fixes S-04, S-05.*
  - [ ] Check file signatures, not just extensions
  - [ ] Cap the uncompressed size of `.xlsx` files (inspect their zip entries) and the page count of PDFs
  - [ ] Parse inside the worker with time and memory limits; sanitize filenames
  - [ ] Rate-limit uploads and jobs per user (e.g. `slowapi`)

- **T5.2 Privacy and retention** · Medium · S · Status: TODO

  *Fixes S-09.*
  - [ ] List every personal-data field; set retention periods for source files and reports
  - [ ] Allow export and deletion per class
  - [ ] Never send student data to the LLM (it isn't today — keep it that way)
  - [ ] Keep access logs; review compliance with India's DPDP Act 2023 (D-14)

- **T5.3 Performance** · Low · M · Status: TODO
  - [ ] Add pagination and indexes for new query paths
  - [ ] Load-test 300 students × 40 questions × 10 assessments

- **T5.4 Deployment and monitoring** (deliberately last) · Low · M · Status: TODO

  *Fixes B-19, S-07, S-11.*
  - [ ] Dockerfiles for the API, the worker and the web app; local Docker Compose setup
  - [ ] Staging and production environments; migrations as a deploy step
  - [ ] Health endpoints and JSON logs with request IDs; never document text
  - [ ] Sentry and job metrics

---

## 6. Done log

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
| 2026-10-11 | T0.3 | Fixed B-07, B-17, B-18, B-22, S-06: Decimal fields serialized as JSON numbers via JsonDecimal (fixes NaN%); re-raised ServiceError/HTTPException in routes with generic 502 returning sanitized message; HTTP middleware ensuring 500s retain CORS headers; unified error response format; model_dump(exclude_unset=True) for PATCH allowing null clears; Literal statuses/types and Field validations on request schemas. | | Agent |
| 2026-10-11 | — | Assessment description field removed from UI and API (DB column kept, unused): removed from AddAssessmentModal, EditAssessmentModal, frontend types/services, and backend schemas; database column kept intact without migration (DEC-22). | | Agent |
| 2026-10-11 | T0.1 | Reproducible environment (fixes B-23): pinned `requirements.txt` to installed versions with `requests` added, created `requirements-dev.txt` with pinned `pytest` and `httpx`; added `backend/.python-version` (3.13); rejected `.xls` marks uploads with 400 and clear migration message (.xlsx only, DEC-23); created root `README.md` with Windows run steps and prerequisites. | | Agent |
| 2026-10-11 | T0.5 | Stop marks import losing data (fixes B-01, B-02, B-05, B-06, B-09, B-10): sub-part header detection requires empty student ID and >=50% sub-part labels (students named 'A' / Div A/B import); skip and report ID-less empty rows and Max Marks rows (warns on max_marks mismatch, excludes from students); reject rows with marks but no ID; shared `normalize_question_id` stripping Q/Q./spaces/dots for QP, marks, attainment; support whole-question column (B-06) as parent fallback; reject out-of-range marks with cell reference (B-09, collects all errors); blank names stay empty string never 'nan' (B-10); verified with 10 synthetic openpyxl tests. | | Agent |
| 2026-10-11 | T0.9 | Lock down legacy endpoints and API key (fixes S-02, S-03; decides D-16): legacy routes `/extract`, `/attainment`, `/attainment/report` registered on `legacy_router` and only included when `ENABLE_LEGACY_ROUTES=true` (default off -> 404); API key check uses `hmac.compare_digest`; documented that `NEXT_PUBLIC_*` is not a security boundary; verified with test in `test_t09_legacy.py`. | | Agent |
| 2026-10-11 | T0.6 | Fixed report generation bugs (B-08, B-14, B-15): built report from saved DB rows via `ReportContext` dataclass (program name, COs, POs, PSOs, and mappings correctly mapped to codes/strengths instead of raw AI keys); 409 OwnershipMismatchError if course policy class != calculation class; Question Attainment sheet has 1 row per question with joined COs (e.g. 'CO1, CO3'); absolute `REPORTS_DIR` directory (defaults to `<backend>/output/reports`); reuse existing report on download unless `regenerate=true` flag set; updated `DownloadSection.tsx` to reuse by default with separate regenerate option; verified with in-memory `test_t06_report.py`. | | Agent |
