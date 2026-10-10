# AttainX: codebase audit and implementation plan

*Date: 2026-09-30*

**What I did:**
- Read every tracked backend and frontend source file, both Alembic migrations, and the `docs/` notes.
- Ran `tsc` and ESLint.
- Wrote throwaway scripts in the session scratchpad to reproduce suspected bugs. **No repo files were changed.**

**What I couldn't do without your environment:** no live Supabase or Ollama run, no Alembic drift check, and no LLM run on the sample PDFs.

**Status tags:**
- **C** = confirmed by reading the code.
- **R** = reproduced by running the code offline.
- **L** = likely, but needs checking against the live DB, the LLM or real files.

Sections 6–16 are new recommendations unless they cite a finding ID (B-xx for bugs, S-xx for security).

---

## 1. Executive summary

**The foundations are solid.**
- The Postgres schema is normalized, and its composite foreign keys make cross-class data mixing impossible at the database level.
- The routes → services → modules layering is clean and service errors are typed.
- Calculation history is never overwritten, and the frontend already talks to the real API.

**The end-to-end pipeline can't yet be trusted for accreditation numbers:**
1. **Marks import silently loses students (R).** With a "Div" column holding A, A, B, two of three students vanished. A single "Max Marks" row rejects the whole file (R).
2. **Question IDs often don't match between the question paper (QP) and the marks sheet (R).** For example "1(a)" vs "Q1(a)", or "Q.1" vs "Q1".
3. **Every QP upload adds a duplicate question set (C).** The workspace re-uploads the QP on every Generate and every retry.
4. **Extracted Course Policy (CP) and QP data goes straight into calculations with no human review.** The UI never shows validation warnings (C).
5. **The UI shows "NaN%" overall attainment (R)**, because decimals arrive as strings. The class dashboard shows **hardcoded fake CO/PO charts (C)**.
6. **The report's CO-PO mapping sheet is blank (R)** because of a key mismatch. The report also holds static values with no formulas and no PO attainment, so it can't be audited.
7. **Each extraction freezes the whole API for minutes (C).** There is **no authentication**: the optional API key is shipped to every browser, and the legacy endpoints bypass it (C).

**Recommended direction:** make every stage a versioned, reviewable artifact.

> Upload → background extraction → **DRAFT** → human review/edit → **APPROVED (immutable)** → generate a marks template from the approved question set → upload the filled template (strict validation, dry run) → calculate with a config snapshot → formula-based attainment workbook with an audit trail.

**Order of work:**
- **Phase 0:** stabilize today's flow.
- **Phase 1:** add user accounts, file storage, background jobs, versioning and an audit log.
- **Phase 2:** add CP/QP review.
- **Phase 3:** add the marks template.
- **Phase 4:** build calculation engine v2 and the reports.
- **Phase 5:** hardening, with deployment as the very last task.

The methodology questions in §16 need answers before Phase 4.

---

## 2. Current architecture overview

```
Next.js 16 / React 19 (client components)       FastAPI (one process)                        External
┌────────────────────────────────┐   fetch   ┌───────────────────────────────────────┐
│ DataProvider: courses→classes→ │ ────────▶ │ /api/v1/* routers (optional X-API-Key) │
│   assessments (eager N+1 load) │           │   └ services/*  (persistence)          │──▶ Postgres (Supabase)
│ Workspace "Generate" =          │           │       ├ modules/cp, qp  (LLM) ────────│──▶ Ollama qwen2.5:7b @127.0.0.1
│   QP upload → marks upload →    │           │       ├ modules/marks   (pandas)      │
│   calculation (one long await)  │           │       ├ modules/attainment (pure fns) │
│ "Download" = new report/click   │           │       └ modules/report  (openpyxl) ───│──▶ local disk output/reports
└────────────────────────────────┘           │ Legacy (no auth): /extract, /attainment,│
                                              │   /attainment/report (one shared file) │
                                              └───────────────────────────────────────┘
```

**Data model:**
- Course → Class → CoursePolicy, which owns its COs, POs, PSOs and CO→PO/PSO mappings.
- Class → Assessment → Questions, with a many-to-many Question↔CO table. Assessment → MarksUpload → StudentMark.
- AttainmentCalculation → QuestionAttainment and COAttainment; Report.
- `Document` stores metadata only; **the original uploaded files are thrown away.**

**CP extraction:**
1. PyMuPDF/pdfplumber pull out text and tables.
2. Up to 5 LLM calls run one after another: metadata, COs, POs (tried by regex first), the mapping, and the assessment scheme.
3. For the mapping, table cells are aligned by code; the LLM only converts notation such as H/M/L to numbers.
4. Pydantic parses the result, then a rule-based validator checks it.

**QP extraction:** one LLM call, which is told not to infer CO tags.

**Marks:** heuristic header detection in the first 10 rows. Only columns labelled with a leading `Q` are recognized.

**Attainment:**
- Per question: % of students scoring at least 40% of max marks.
- Per CO: average of its questions' %, weighted by max marks. A question tagged with several COs counts fully toward each.
- Not computed: attainment levels, PO/PSO attainment, or any rollup across assessments.

**Runtime and tooling:**
- The repo's `.venv` is empty. Dependencies are in the global Python 3.13, unpinned, and include **pandas 3.0.0**.
- There is no Docker setup, no CI and no test suite. Two ad-hoc scripts hardcode `C:\Users\MANAV\…` paths.
- `tsc` reports no errors; ESLint reports 5 errors and 23 warnings.

**Some of `docs/` is out of date:**
- It says the report output directory was made absolute; only `main.py`'s was.
- The report generator's docstring says marks import never captures student IDs; it does now.

---

## 3. Codebase and security audit (by area)

| Area | Strengths | Main weaknesses |
|---|---|---|
| DB schema | Composite FKs enforce ownership; history is kept; a missing mark (NULL) is kept distinct from 0 | No draft/approved states or versions. RESTRICT FKs block editing questions and COs once used; review needs copy-on-write versions to work with them. No users, ownership or audit log. A calculation doesn't record which CP or QP version it used. |
| API / services | Consistent layering; typed errors; one central error handler | Blocking work inside async routes; 404/409 get disguised as 502; inconsistent PATCH behavior; no way to delete child records; no pagination |
| CP/QP extraction | Careful prompts; table cells aligned by code; "don't fabricate" rules | No review step, no record of where each value came from, no confidence scores. No OCR, and PDF errors are silently swallowed. DOCX and multi-set papers unsupported. Raw LLM output printed to stdout. |
| Marks | NULL vs 0 kept apart; multi-row headers handled | Heuristics drop data silently; `Q`-prefix-only column labels; no max-marks bounds; one row without an ID rejects the file |
| Attainment | Pure functions shared by both flows | Parent-question fallback unreachable in the saved-data flow; threshold defined in two places; no absent or optional-question policy; rounding happens mid-calculation |
| Reports | Workbook builder exists; NBA 12-sheet scaffold exists | Key mismatch blanks the mapping sheet; values instead of formulas; relative file path on local disk; a new file per click; NBA builder unused |
| Frontend | Real API client; loading/error states; delete confirmations | Fake charts and mock mapping dialog; results lost on refresh; decimals arrive as strings; validation never shown; N+1 loading; no auth |
| Security | Upload size cap; no secrets in git | No login or permissions; API key visible to browsers; unauthenticated legacy endpoints (including a shared report file); no rate limits; internal error text reaches users; student data unprotected |
| Quality | Type-check passes | No tests or CI; unpinned dependencies; dead code; generated files committed to git |

---

## 4. Bugs and vulnerabilities

### 4a. Correctness bugs

The workspace page is [page.tsx](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx).

| ID | Severity | Tag | Finding | Evidence |
|---|---|---|---|---|
| B-01 | Critical | R | Marks: data rows holding a single letter a–h or a roman numeral i–v are read as header rows (e.g. a "Div" column with A/B, or a student named "A"), so those students **silently disappear**. Test: 3 students with Div = A, A, B → only 1 imported. | [marks_extractor.py:75-81](../backend/modules/marks/marks_extractor.py#L75-L81) |
| B-02 | Critical | R | Any data row without a student ID rejects the **whole** upload with the misleading "Could not find a student-identifier column". Examples: a "Max Marks" row, a blank spacer row, a footer. The legacy flow also counts the Max Marks row as a student's score. | [marks_upload_service.py:81-90](../backend/services/marks_upload_service.py#L81-L90) |
| B-03 | Critical | C | Every QP upload **adds** a new question set; earlier ones are never removed, and nothing makes a question number unique within an assessment. The workspace re-uploads the QP on every Generate, including retries after a failed marks step. Which set's CO tags get used is then undefined, because lookups are ordered only by `display_order`. | [question_service.py:83-116](../backend/services/question_service.py#L83-L116), [page.tsx:108](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L108) |
| B-04 | High | L | If duplicate question sets were checked against different CP versions, the CO lookup mixes rows from both policies. A result row can then pair a question with a CO it isn't mapped to, which breaks a foreign key and returns an unhandled 500. | [attainment_calc_service.py:84](../backend/services/attainment_calc_service.py#L84), [attainment.py:162](../backend/models/attainment.py#L162) |
| B-05 | Critical | R | Question IDs don't match between QP and marks for common numbering: QP "1(a)", "Q.1", "1" never match marks "Q1(a)", "Q1". Marks column labels without a leading "Q" ("1", "2(a)") aren't recognized at all, so the upload is rejected. There are two different `normalize_question_id` functions. | [marks_normalizer.py](../backend/modules/marks/marks_normalizer.py), [attainment_service.py:36-49](../backend/modules/attainment/attainment_service.py#L36-L49) |
| B-06 | High | C | A marks column holding a whole question's total (e.g. "Q1" when the paper has Q1(a) and Q1(b)) is thrown away at upload; only exact matches are saved. The engine has a fallback for exactly this case, but in the saved-data flow it can never run, so those questions are silently skipped. The legacy and saved-data flows give different answers for the same files. | [marks_upload_service.py:121-129](../backend/services/marks_upload_service.py#L121-L129) |
| B-07 | Critical | R | FastAPI returns decimal fields as JSON strings (`"66.7"`), but the frontend types them as numbers. `overallAttainmentPercentage` then joins strings instead of adding them (`0+"66.7"+"50.0"` → `"066.750.0"`), which shows as **NaN%**. Every decimal field is affected. | [attainment.ts:58](../frontend/services/attainment.ts#L58) |
| B-08 | High | R | The report's Mapping sheet has **no CO/PO/PSO IDs or strengths**, and "Program Name" is blank. The generator reads keys like `co_id`, `po_id`, `program_name`, but the CP schema produces `id` and `program`; its own docstring says to verify this "before wiring real data". The report also uses the unreviewed raw AI output instead of the saved rows. | [report_generator.py:131](../backend/modules/report/report_generator.py#L131), [:162-175](../backend/modules/report/report_generator.py#L162-L175), [reports.py:38-41](../backend/routes/reports.py#L38-L41) |
| B-09 | High | R | Marks outside 0 to max are accepted and marked valid (99 on a 10-mark question, −3), and they count toward the threshold. | [marks_validator.py](../backend/modules/marks/marks_validator.py) |
| B-10 | Medium | R | Under pandas 3.0, a blank name cell becomes the literal text "nan", so the student is saved with the name "nan". | [marks_parser.py:141-149](../backend/modules/marks/marks_parser.py#L141-L149) |
| B-11 | Medium | C | The threshold is defined twice: `THRESHOLD_PCT = 40` is stored on the calculation, but a hardcoded `0.40` is what's actually used. | [attainment_calc_service.py:61](../backend/services/attainment_calc_service.py#L61), [attainment_service.py:289](../backend/modules/attainment/attainment_service.py#L289) |
| B-12 | High | C | Optional ("attempt any N of M") questions are extracted as `choice_group` but never used in the calculation. An unattempted optional question entered as 0 counts as a fail. Excluding absent students ("AB") happens implicitly, not as a stated policy. | [marks_parser.py:63](../backend/modules/marks/marks_parser.py#L63) |
| B-13 | Low | C | Each question's % is rounded to 1 decimal before the CO average, so CO values can't be reproduced exactly by a spreadsheet formula. | attainment_service.py |
| B-14 | Medium | C | In the report's Question Attainment sheet, a question tagged with several COs appears once per CO. | [report_service.py:52-63](../backend/services/report_service.py#L52-L63) |
| B-15 | Medium | C | Reports are written to a relative `output/reports` path (depends on the working directory) on local disk. Every Download click generates and stores a new report. | [report_service.py:29](../backend/services/report_service.py#L29), [DownloadSection.tsx:24](../frontend/components/assessment-workspace/DownloadSection.tsx#L24) |
| B-16 | Critical | C | The upload routes are `async def` but call blocking LLM, pandas and DB code, which stalls the server's single event loop. **The entire API freezes** for every user during each extraction: a CP is up to 5 LLM calls in a row, each with a 300 s timeout and one retry. A DB connection and transaction also stay open through the LLM calls. | [course_policies.py:29-43](../backend/routes/course_policies.py#L29-L43), [questions.py:37](../backend/routes/questions.py#L37), [marks.py:41](../backend/routes/marks.py#L41) |
| B-17 | High | C | The CP and QP routes catch every `Exception` and re-raise it as a 502 "extraction failed" that includes the raw error text. So a missing class (should be 404), an ownership mismatch (should be 409) or a DB integrity error all appear as extraction failures. | [course_policies.py:40-43](../backend/routes/course_policies.py#L40-L43), [questions.py:52-55](../backend/routes/questions.py#L52-L55) |
| B-18 | High | R | Unexpected 500 errors go out without CORS headers, so the browser shows "Failed to fetch" instead of the error message. Reproduced on a small replica of `main.py`'s handler and middleware setup. | [main.py:91-97](../backend/main.py#L91-L97) |
| B-19 | High | C | The API refuses to start unless Ollama is running, and it launches `ollama serve` itself. If Ollama isn't ready within 30 s, even the plain create/read/update/delete endpoints are down. | [main.py:103-141](../backend/main.py#L103-L141) |
| B-20 | High | C | "Add class" creates the class, then uploads the CP. If extraction fails, the class exists in the DB but not in the UI, and retrying gives a 409 duplicate. There's no UI to upload a CP for an existing class, so **that class can never get attainment**. | [DataProvider.tsx:295-310](../frontend/components/providers/DataProvider.tsx#L295-L310) |
| B-21 | High | C | Once any data exists, deletion is impossible. There are no delete endpoints for questions, course policies, students, calculations or reports, and the database blocks deleting parents that still have children, so every class or assessment with an upload returns 409 forever. | [assessment_service.py:70-81](../backend/services/assessment_service.py#L70-L81) |
| B-22 | Medium | C | Updating a course or class ignores `null`, so optional fields can't be cleared. `AssessmentUpdate.status` accepts any string. There are no length, non-negative or academic-year format checks. | [course_service.py:48-52](../backend/services/course_service.py#L48-L52), [assessment.py:21](../backend/schemas/assessment.py#L21) |
| B-23 | High | C | `requests` is used but missing from requirements. `.xls` files are accepted, but the `xlrd` library they need is neither listed nor installed, so they fail with "No sheets found". No dependency versions are pinned; the pandas 3.0 upgrade is what caused B-10. | [requirements.txt](../backend/requirements.txt) |
| B-24 | High | C | The PDF extractors swallow every error. Encrypted, corrupt or scanned PDFs produce empty text, but the LLM is still called on it (a fabrication risk). There's no OCR. | [cp_extractor.py:20](../backend/modules/cp/cp_extractor.py#L20), [pdf_utils.py:18](../backend/shared/pdf_utils.py#L18) |
| B-25 | Medium | C | The CP validator doesn't catch duplicate CO or PO codes. The database then rejects the insert, which shows up as a 502 because of B-17. | [cp_validator.py](../backend/modules/cp/cp_validator.py) |
| B-26 | High | C | Workspace page problems:<br>• Results are lost on refresh even though they're saved.<br>• "Students" shows the first question's count, not the class size.<br>• Max marks falls back to a made-up 100.<br>• QP and marks validation results are never shown, so questions without CO tags are silently excluded. | [page.tsx:228](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L228), [:309](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L309) |
| B-27 | Medium | C | The most recent CP is used automatically, even when it's still marked as needing review. | [page.tsx:93-94](../frontend/app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx#L93-L94) |
| B-28 | Low | C | Dead or half-built code:<br>• `_resolve_question_hierarchy` is never called; the only unit tests test it, and it wrongly groups "Q10(a)" under "Q1".<br>• `generate_nba_workbook` is never called.<br>• `shared/excel_utils.py` and `shared/text_normalizer.py` are unused.<br>• `llm_client.py` exists as two copies. | [qp_parser_ai.py:143](../backend/modules/qp/qp_parser_ai.py#L143) |

### 4b. Security and privacy

| ID | Severity | Tag | Finding |
|---|---|---|---|
| S-01 | Critical (before any shared deployment) | C | No login and no permission checks. Every course, class, student and mark can be read and changed by anyone who can reach the API. |
| S-02 | High | C | The optional API key is meant to be set as `NEXT_PUBLIC_API_KEY`, which Next.js bakes into the browser JavaScript, so it is public. It's also compared with a non-constant-time check. [main.py:49-57](../backend/main.py#L49-L57), [apiClient.ts:8](../frontend/services/apiClient.ts#L8) |
| S-03 | High | C | The legacy `/extract`, `/attainment` and `/attainment/report` routes skip the API key. `/attainment` writes one shared report file, and `/attainment/report` serves the latest one to anyone, so one user's results leak to another. These routes also trigger unlimited LLM work. [main.py:170-275](../backend/main.py#L170-L275) |
| S-04 | High | C | No rate limits or concurrency caps on LLM work. Together with B-16, a handful of uploads can take the service down. |
| S-05 | Medium | C / L | File checks look only at the extension. The 20 MB limit applies to the compressed upload, so a small `.xlsx` can expand far larger (a "zip bomb", L). Untrusted PDFs and spreadsheets are parsed inside the API process with no timeouts. |
| S-06 | Medium | C | Internal error text is sent to users (B-17). |
| S-07 | Medium | C | Raw LLM responses and Ollama error bodies are `print`ed, so document content ends up in logs. There's no structured logging and no request IDs. [llm_client.py:87-104](../backend/modules/cp/llm_client.py#L87-L104) |
| S-08 | Low | L | Text inside an uploaded document could try to steer the extraction (prompt injection). The damage is limited because the output is just data, and human review mitigates it further. |
| S-09 | Medium | C | Student personal data (IDs, names, marks) has no access control, no audit log and no retention policy. Generated reports sit on disk with no authentication. |
| S-10 | Medium | L | Check whether Row Level Security is enabled on the Supabase tables. If a Supabase public key is ever used from the frontend, tables without it would be exposed. |
| S-11 | Low | C | Allowed origins are hardcoded to localhost, with no production config. `next.config.ts` sets no security headers such as CSP. |

---

## 5. Broken, incomplete or disconnected functionality

| Feature | State | Evidence |
|---|---|---|
| Human review of CP/QP | Not built. The "needs review" status is set but never used. The QP schema comments already plan a faculty "tick-table" for untagged COs. | [course_policy_service.py:81](../backend/services/course_policy_service.py#L81), [qp_schema.py:19](../backend/modules/qp/qp_schema.py#L19) |
| Quiz "Map Questions" dialog | Mock data: fixed questions 1–12 × CO1–6, with text claiming they were "extracted from the uploaded Question Paper". The mapping is never sent anywhere, but the dialog still blocks Generate. | [QuestionMappingModal.tsx:15-16](../frontend/components/assessment-workspace/templates/QuestionMappingModal.tsx#L15-L16) |
| Class dashboard CO/PO charts | Hardcoded numbers shown as if real | [ChartsSection.tsx:14-29](../frontend/components/class-dashboard/ChartsSection.tsx#L14-L29) |
| PO/PSO attainment | Not computed anywhere | attainment modules |
| Rollups across assessments | Not built. The CP's assessment-scheme weightings are extracted but never used (BE-003). | course_policies.assessment_scheme |
| Marks-only assessments (Project, etc.) | Always fail with "no questions" (BE-005) | workspace page |
| Viewing, history and re-upload of a CP | The backend supports it; there's no UI, and no way to upload a CP for an existing class (FE-002, B-20) | services/classes.ts |
| Student roster | Created only as a side effect of marks upload. No UI, and no create, edit or delete API (FE-001). | student_service.py |
| History of marks uploads, calculations and reports | The backend supports it; there's no UI (FE-003, FE-004) | routes |
| Original uploaded files | `storage_path` is never set, so nobody can review the source document or re-run extraction | services |
| `template_version`, `file_hash`, `parent_question_id` | Database columns that are never written | services |
| NBA 12-sheet workbook | The builder exists but is never called. It refers to `NBA_Data_Collection_Template_DLD_DJ.xlsx` and a scope addendum that aren't in the repo. | [report_generator.py:606](../backend/modules/report/report_generator.py#L606) |
| Average marks per question | Missing; the table column shows "—" (BE-002) | WorkspaceTablesSection.tsx |
| Profile, sign-out, help | Buttons that only change local UI state (BE-001, BE-006) | AccountPanel.tsx |
| DOCX papers; multi-set papers (Set A/B) | The sample files include both (`qp_cap/MT2-CVT QP.docx`, `DBMS_MT2_Set1,2,3.pdf`), but the pipeline only accepts PDFs and assumes a single set | [questions.py:43](../backend/routes/questions.py#L43) |
| Legacy one-shot pipeline | Duplicates the `/api/v1` flow and behaves differently (B-06) | main.py |

---

## 6. Recommended target architecture

**Principles:**
1. The AI proposes and a person approves.
2. Approved artifacts can't be changed, only replaced by a new version.
3. Every number can be traced back to its inputs, its settings and the engine version.
4. Long-running work runs as a background job.
5. The server checks permissions on every request.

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

**Key decisions:**
- **Copy-on-write versioning.** Editing an APPROVED item creates a new DRAFT, and the old version stays referenced by old calculations. This works *with* the existing RESTRICT foreign keys instead of loosening them.
- **A `question_sets` table.** Questions belong to a set, and question numbers are unique within a set.
- **A record of where each value came from.** Every extracted row gets `provenance` (method: regex, table, llm or manual; page; source text; confidence; original value) plus `edited_by` and `edited_at`.
- **Background jobs** in a Postgres `jobs` table with one worker process. Redis isn't needed at this scale, and the 4 GB GPU limits you to one LLM call at a time anyway.
- **An `ExtractionProvider` interface** with an Ollama implementation and a fake one for tests. The model, URL and prompt version become configurable and are recorded per job.
- **Private object storage** (Supabase Storage, signed URLs) for source files, templates and reports.
- **An `attainment_configs` table** holding the threshold, level bands, absent/optional/multi-CO policies, the CO→PO method and the direct/indirect weights. Each calculation stores a snapshot.
- **An append-only `audit_log`.**
- **Frontend:**
  - Replace the eager global DataProvider with per-page queries (TanStack Query).
  - Turn the assessment workspace into a step-by-step flow.
  - Add dedicated review screens.
  - Generate the frontend's TypeScript types from the backend's OpenAPI spec.

---

## 7. Detailed implementation roadmap

Sizes assume one developer who knows this codebase: **S** ≤ 2 days · **M** 3–5 days · **L** 6–10 days · **XL** more than 10 days.

### Phase 0 — Stabilize (today's flow gives correct numbers or fails loudly)

**T0.1 Reproducible environment**
*High · S · Depends on: none*
- **Problem / evidence:** `requests` is missing, `.xls` needs `xlrd`, nothing is pinned, the `.venv` is empty, and the pandas 3 upgrade changed parsing behavior (B-23, B-10).
- **Solution:**
  - Pin versions in `requirements.txt` and `requirements-dev.txt` (pytest, httpx).
  - Add `requests`.
  - Reject `.xls` with a clear message; the template will be `.xlsx`.
  - Add a root README with setup steps and a `.python-version` file.
- **Files:** `backend/requirements*.txt`, `README.md`, `routes/marks.py`.
- **Risks:** pandas 2 vs 3 changes how marks are parsed; run the T0.5 test workbooks on both before choosing.
- **Tests:** install in a clean environment and run an import check in CI.
- **Done when:** a fresh clone can install, migrate and start using only the README.

**T0.2 Non-blocking extraction; Ollama optional at startup**
*Critical · S · Depends on: none*
- **Problem / evidence:** B-16, B-19.
- **Solution** (interim, until T1.3):
  - Make the three upload handlers plain `def`, so FastAPI runs them in its thread pool, and read the upload synchronously with the same size limit.
  - Don't hold a DB transaction through LLM calls: load what you need, close the session, extract, then persist in a new transaction.
  - Wrap LLM calls in a process-wide semaphore(1) so only one runs at a time.
  - Replace the startup failure with a `/health/llm` check and a clear 503 from the extraction endpoints; stop launching `ollama serve` from the API.
- **Files:** `routes/course_policies.py`, `routes/questions.py`, `routes/marks.py`, `main.py`, `services/course_policy_service.py`, `services/question_service.py`, `modules/*/llm_client.py`.
- **Risks:** the upload request still takes minutes, so the browser or a proxy may time out (acceptable until T1.3); concurrent uploads queue behind the semaphore.
- **Tests:** with a deliberately slow fake LLM, `GET /courses` answers in under 200 ms during an extraction; the app starts with no Ollama.
- **Done when:** the API stays responsive during extraction and starts without Ollama.

**T0.3 Error handling and API contract**
*Critical · M · Depends on: none*
- **Problem / evidence:** B-07, B-17, B-18, B-22, S-06.
- **Solution:**
  - Return decimals as JSON numbers using a shared type: `Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]`.
  - In routes, re-raise `ServiceError` before any catch-all, and never include raw exception text in responses.
  - Add an HTTP middleware inside CORS that turns unexpected errors into the standard JSON error, so they carry CORS headers.
  - Use one error format for `HTTPException` and request-validation errors.
  - Make every update endpoint change only the fields actually sent.
  - Use `Literal` types for statuses and assessment types, and add `Field(ge=0, max_length=…)` checks.
  - Generate the frontend's TypeScript types from the OpenAPI spec with `openapi-typescript`.
- **Files:** `schemas/*`, `routes/*`, `main.py`, `frontend/services/*`.
- **Risks:** stricter checks could reject existing data, so apply them to request schemas only.
- **Tests:** an OpenAPI check that no numeric field is typed as a string; error format and CORS headers on 404/409/422/500; a CP upload to a missing class returns 404.
- **Done when:** the workspace shows a real overall %, and no raw exception text reaches users.

**T0.4 One question set per assessment (interim)**
*Critical · M · Depends on: T0.3*
- **Problem / evidence:** B-03, B-04.
- **Solution:**
  - Uploading a second QP returns 409 when questions already exist.
  - Add `DELETE /assessments/{id}/questions`, allowed only when no marks or calculations use them; the error names what's blocking it.
  - The workspace uploads the QP only if none exists, shows the saved questions, and offers an explicit "Replace question paper" action.
  - A migration removes duplicates, then adds `UNIQUE(assessment_id, question_no)`.
- **Files:** `services/question_service.py`, `routes/questions.py`, a new Alembic revision, the workspace page.
- **Risks:** Supabase may already hold duplicate sets that marks refer to; the migration must keep the referenced set and report conflicts, never delete blindly.
- **Tests:** a second upload returns 409; retrying after a marks failure creates no duplicates; the migration works on seeded duplicates.
- **Done when:** the database makes duplicate question numbers within an assessment impossible.

**T0.5 Stop marks import losing data (hotfix)**
*Critical · M · Depends on: T0.1*
- **Problem / evidence:** B-01, B-02, B-05, B-09, B-10.
- **Solution:**
  - Treat a row as a sub-part header only if its student-ID cell is empty *and* at least half the question columns hold sub-part labels.
  - Skip rows with no ID and report them ("Row 3 skipped: no student ID"); reject only rows that have marks but no ID.
  - Recognize a "Max Marks" row and check it against each question's `max_marks`.
  - Check at upload that every mark is between 0 and max, and report the cell reference.
  - Turn "nan" names into empty values.
  - Match marks columns against the saved question list with **one** shared normalizer covering the Q prefix, dots, spaces and case, so "1" and "2(a)" work.
- **Files:** `modules/marks/marks_extractor.py`, `marks_parser.py`, `marks_normalizer.py`, `marks_validator.py`, `services/marks_upload_service.py`, `modules/attainment/attainment_service.py`.
- **Risks:** this is still guesswork about layout; it's a stopgap until the Phase 3 template becomes the supported path.
- **Tests:** one test workbook per reproduced bug in §4, with expected student and mark counts; a property test that imported rows plus reported-skipped rows always equals total rows.
- **Done when:** every test workbook imports correctly or fails with a message naming the cell.

**T0.6 Correct reports**
*High · M · Depends on: T0.3*
- **Problem / evidence:** B-08, B-14, B-15.
- **Solution:**
  - Build the report from the saved database rows (course, class, CP rows, questions, calculation) via one `ReportContext` object, not from the raw AI output.
  - Fix the key names.
  - Write one row per question, listing all its COs.
  - Use an absolute output directory for now (moves to storage in T1.4).
  - Check that the chosen `course_policy_id` belongs to the calculation's class.
  - Have Download reuse the existing report for a calculation instead of generating a new one each time.
- **Files:** `services/report_service.py`, `modules/report/report_generator.py`, `routes/reports.py`, `DownloadSection.tsx`.
- **Risks:** the exact NBA layout isn't documented because the template file is missing (Q12).
- **Tests:** open the generated workbook with openpyxl and check that mapping cells equal the database strengths and each question appears once.
- **Done when:** the Mapping sheet matches the CP exactly for a test policy.

**T0.7 Stop showing fake data in the UI**
*High · M · Depends on: T0.3, T0.4*
- **Problem / evidence:** B-26, B-27, and the fake charts and mock dialog in §5.
- **Solution:**
  - Show an empty state on the class charts until real rollups exist (T4.5).
  - Remove the Quiz dialog gate; until T2.3, show the real extracted questions and CO tags read-only.
  - Load the latest calculation and questions when the page opens.
  - Show QP and marks validation warnings, and require an explicit "continue" when questions are untagged or columns unmatched.
  - Show which CP version is in use and its status, the real student count, and no invented max marks.
- **Files:** `ChartsSection.tsx`, `QuizAssessmentTemplate.tsx`, `QuestionMappingModal.tsx`, the workspace page, `StatisticsSection.tsx`.
- **Risks:** the app will look less "finished", which is intended.
- **Tests:** a CI check that no hardcoded attainment arrays remain; a Playwright smoke test against a mocked API.
- **Done when:** every number on screen comes from the API, and refreshing keeps the results.

**T0.8 Class, CP and delete lifecycle**
*High · M · Depends on: T0.3*
- **Problem / evidence:** B-20, B-21.
- **Solution:**
  - "Add class" only creates the class.
  - The class page gets a Course Policy panel for upload, re-upload, status and history, using the endpoints that already exist.
  - Add delete for course policies nothing refers to, calculations and reports.
  - Add archiving (`archived_at`) for classes and assessments, so accreditation history is kept.
  - Confirm archiving by having the user type the assessment's name.
- **Files:** `DataProvider.tsx`, `AddClassModal.tsx`, the class page, `services/*`, `routes/*`, a migration.
- **Risks:** every query must then filter out archived rows; add a shared helper for it.
- **Tests:** delete and archive flows; the 409 message lists what is blocking the delete.
- **Done when:** any mistaken upload can be removed or replaced from the UI.

**T0.9 Lock down the legacy endpoints and API key**
*High (Critical if the API is exposed) · S · Depends on: none*
- **Problem / evidence:** S-02, S-03.
- **Solution:** remove `/extract`, `/attainment` and `/attainment/report`, or hide them behind an `ENABLE_LEGACY_ROUTES` flag that defaults to off. Compare keys with `hmac.compare_digest`, and document that `NEXT_PUBLIC_*` values are public. The real fix is T1.1.
- **Files:** `main.py`, `.env.example`.
- **Risks:** someone may use these routes for manual testing; offer a CLI script instead.
- **Tests:** the legacy routes return 404 by default.
- **Done when:** no unauthenticated route triggers LLM work or serves report files.

**T0.10 Test harness and CI**
*High · M · Depends on: T0.1*
- **Problem / evidence:** no test suite; the ad-hoc scripts hardcode local Windows paths; no CI.
- **Solution:**
  - `backend/tests/` with pytest, a Postgres service container, test-data factories and a fake LLM provider.
  - Recorded LLM responses for the sample documents.
  - GitHub Actions running pytest, `alembic upgrade head` plus `alembic check`, `tsc`, `eslint` and `next build`.
- **Files:** `backend/tests/**`, `.github/workflows/ci.yml`, `docker-compose.test.yml`.
- **Risks:** the sample PDFs and sheets may contain real student data (they're gitignored); keep test fixtures synthetic or redacted.
- **Done when:** CI blocks merges on failure and includes regression tests for B-01 to B-10.

**T0.11 Repo hygiene**
*Low · S · Depends on: T0.10*
- **Problem / evidence:** B-28, plus generated files committed to git.
- **Solution:**
  - Remove `backend/output/Attainment_Report.xlsx` and `frontend/tsconfig.tsbuildinfo` from git.
  - Delete the unused `shared/*` helpers.
  - Wire up or delete `_resolve_question_hierarchy`.
  - Merge the two `llm_client.py` copies, with the URL and model configurable.
  - Replace `print` with logging, fix the 5 ESLint errors, and bring `docs/` up to date.
- **Done when:** lint is clean and no unused modules remain.

### Phase 1 — Foundations for review

**T1.1 Login and ownership**
*Critical before any shared deployment · L · Depends on: Q1, Q2*
- **Problem / evidence:** S-01, S-02. Approvals and the audit log need a real user.
- **Solution:**
  - Supabase Auth (email, or the institution's Google sign-in). The frontend sends the login token (JWT), and FastAPI verifies it against Supabase's published keys (JWKS) in a `current_user` dependency.
  - A `users` table with roles: ADMIN, COORDINATOR, FACULTY.
  - Either `class_members` (OWNER, EDITOR, VIEWER) or a single `courses.owner_id`, depending on Q1.
  - Every service function receives the acting user and checks their scope.
  - A Next.js middleware route guard, a login page, and real profile and sign-out.
  - Remove the API key.
- **Files:** a new `backend/auth/`, all routes and services, `DataProvider.tsx` (becomes an auth provider), `apiClient.ts`, `frontend/middleware.ts`, `AccountPanel.tsx`.
- **Risks:** this touches every endpoint, so roll it out behind a flag and create the first admin with a CLI command.
- **Tests:** a permissions test for every endpoint × {anonymous, owner, other faculty, coordinator, admin}.
- **Done when:** anonymous requests get 401 and out-of-scope requests get 403 or 404.

**T1.2 Versioned artifacts and provenance**
*Critical · L · Depends on: T0.4, T0.10*
- **Problem / evidence:**
  - No draft or approved states.
  - The RESTRICT foreign keys `fk_student_marks_question_assessment` and `fk_question_attainment_question_co_mapping` block editing questions and COs once they're in use.
  - Calculations don't record which CP or QP they used.
- **Solution:** the §11 schema changes:
  - CP lifecycle columns.
  - `question_sets`, with `questions.question_set_id` and unique `(set, question_no)`.
  - `provenance` JSONB plus `edited_by` / `edited_at` on every extracted row.
  - Calculations pin their input versions and store an input hash.
  - Existing data is back-filled as DRAFT, flagged `legacy_unreviewed`.
- **Files:** `models/*`, new migrations, `services/*`.
- **Risks:** the ownership foreign-key chain has to extend to `question_sets`, so order the migration by hand as in `7edff4725479`; dry-run the back-fill on a copy of the Supabase data first.
- **Tests:** upgrade and downgrade on seeded data; constraint tests (two APPROVED versions impossible; APPROVED rows reject updates).
- **Done when:** every calculation points to exact approved CP and question-set versions.

**T1.3 Background extraction jobs**
*High · L · Depends on: T0.2, T1.4*
- **Solution:**
  - A `jobs` table and a `python -m worker` process that claims jobs with `FOR UPDATE SKIP LOCKED`, sends heartbeats, reclaims stale jobs and retries with backoff.
  - Upload endpoints store the file and return `202 {job_id}`; `GET /jobs/{id}` returns status, step-by-step progress and a user-safe error.
  - A `useJob` polling hook in the frontend.
  - An `ExtractionProvider` interface that records which model and prompt version ran.
- **Files:** `backend/worker/`, `models/job.py`, `routes/jobs.py`, the upload routes, the frontend hook.
- **Risks:** GPU memory allows one job at a time; very long CPs may need splitting.
- **Tests:** full job lifecycle, recovery after a worker crash, cancellation.
- **Done when:** uploads return in under a second and the UI shows live progress.

**T1.4 Source file storage**
*High · M · Depends on: T1.1*
- **Solution:**
  - A private bucket; set `documents.storage_path` and `uploaded_by`.
  - A signed-URL endpoint for the PDF viewer.
  - A warning when an identical file (SHA-256) was already uploaded.
  - Reports move into storage too; use a local-filesystem adapter for development.
- **Tests:** upload and download round trip; access denied outside the user's scope.
- **Done when:** every approved artifact links to its original file.

**T1.5 Audit log**
*High · M · Depends on: T1.1*
- **Solution:**
  - An append-only `audit_log`, written in the same transaction through a service helper, with before/after JSON, a reason and a request ID.
  - Read endpoints per entity.
  - Database grants forbid UPDATE and DELETE on the table.
- **Tests:** every write endpoint produces exactly one audit row.
- **Done when:** the full history of any CO, question, mark or approval can be displayed.

### Phase 2 — Human-in-the-loop CP/QP (design in §8)

**T2.1 Review, edit and approve APIs**
*Critical · L · Depends on: T1.2, T1.5*
- **Problem / evidence:** extracted data is used without review (B-26, B-27), and the "needs review" status goes unused. The requirement is edit access to every field.
- **Solution:**
  - Field-level create/update/delete for CP metadata, COs, POs, PSOs, the mapping grid and the assessment scheme.
  - Question create/update/delete, bulk edit and reorder.
  - `validate`, `approve`, `reject` and `revise` actions.
  - Conflict detection via a `version` column and `If-Match`.
  - Every write is audited.
- **Files:** `routes/course_policies.py`, a new `routes/question_sets.py`, services and schemas.
- **Risks:** the UI's rules could drift from the backend's; the backend is authoritative and the UI calls `/validate`.
- **Tests:** a test per validation rule; approval blocked by errors; a stale update returns 409.
- **Done when:** every extracted field can be edited through the API, and approval is impossible while blocking errors exist.

**T2.2 CP review screen**
*High · L · Depends on: T2.1, T1.4*
- **Solution:** the §8 layout: PDF viewer (pdf.js) beside editable tabs, source badges on each field, a validation panel, approve and reject dialogs, and version history with a diff.
- **Files:** a new route `/[courseSlug]/[classSlug]/course-policy/[policyId]`, components in `components/review/`.
- **Risks:** the CO × PO grid (up to 6 × 15) is hard to use on mobile, so design for desktop first.
- **Tests:** component tests; a Playwright run of upload → edit → approve.
- **Done when:** a teacher can fix any extracted value and approve without leaving the page.

**T2.3 QP review screen (replaces the Quiz dialog)**
*High · L · Depends on: T2.1*
- **Solution:** the §8 question table:
  - Edit question number, text, marks and section.
  - Set an optional-question group with its "attempt k of n" rule.
  - Pick COs, limited to the approved CP's COs.
  - Add, split, delete and reorder questions.
  - A totals bar compared against the assessment's total marks, with untagged questions highlighted.
- **Tests:** the totals logic with optional groups; keyboard-only entry.
- **Done when:** calculation is blocked until the question set is approved, and the mock dialog is deleted.

**T2.4 Workflow gates**
*Critical · M · Depends on: T2.1*
- **Solution:**
  - QP extraction needs an APPROVED CP.
  - Downloading the marks template needs an APPROVED question set.
  - Calculating needs both, plus committed marks.
  - A revised CP marks the question sets built on it as "needs re-approval", and existing calculations as "based on a superseded version".
  - The UI stepper reflects these states.
- **Tests:** a test for each forbidden transition.
- **Done when:** no calculation can use unreviewed data.

**T2.5 Manual entry, revisions and CP reuse**
*Medium · M · Depends on: T2.1*
- **Solution:**
  - "Enter manually" when extraction fails or is rejected.
  - "Create revision" from an APPROVED version.
  - "Copy approved CP to other divisions" of the same course and year, since one CP usually serves several divisions.
- **Tests:** a copied CP keeps its source (`COPIED`, plus the original's ID).
- **Done when:** a class can always be completed even if the AI fails.

**T2.6 More robust extraction**
*Medium · L · Depends on: T1.3*
- **Problem / evidence:** B-24, B-25, and the DOCX and multi-set samples in `qp_cap/`.
- **Solution:**
  - Detect scanned or empty PDFs and fall back to OCR (`ocrmypdf` / Tesseract), or fail with "scanned PDF — enter manually".
  - Report encrypted PDFs clearly.
  - Convert DOCX files (LibreOffice headless or `python-docx`).
  - Detect "Set A/B" papers and handle them as decided in Q5.
  - Check for duplicate CO/PO codes.
  - Record a confidence score per field.
  - Measure accuracy against approved documents (precision and recall per field).
- **Risks:** OCR quality and CPU time.
- **Tests:** a reference-output test for each sample document.
- **Done when:** each sample in `test_cp/`, `test_qp/` and `qp_cap/` extracts within the agreed accuracy, or fails with a message the teacher can act on.

### Phase 3 — Standardized marks template (design in §9)

**T3.1 Student roster**
*High · M · Depends on: T1.1*
- **Problem / evidence:** students are only created as a side effect of marks upload, with no API or UI for them (FE-001).
- **Solution:** a roster page with add, edit and deactivate, plus a roster import template (ID, name, optional email, status). The student-ID format is set per institution (Q9).
- **Tests:** import validation; IDs unique within a class.
- **Done when:** the marks template can be pre-filled with the class roster.

**T3.2 Template generator**
*High · M · Depends on: T2.4, T3.1*
- **Solution:** `GET /question-sets/{id}/marks-template.xlsx` produces the §9 layout: locked headers, a CO row and a max-marks row, per-cell validation, the roster pre-filled, and a hidden, signed metadata sheet.
- **Tests:** the file opens in Excel and LibreOffice; the validation rules are present; the signature verifies.
- **Done when:** the template's columns exactly match the approved question set.

**T3.3 Template validator and dry-run import**
*Critical · L · Depends on: T3.2*
- **Solution:**
  - Apply the §9 rules and collect every error instead of stopping at the first.
  - `POST …/marks-uploads?dry_run=true` returns a preview plus errors with cell references.
  - Committing writes everything in one transaction, stores the file, and records the template version, question set and file hash.
  - Offer a download of the workbook with problem cells highlighted.
  - Reject non-template files with "download the template" guidance.
  - Take the heuristic parser off the main path; keep it only as an admin "convert legacy sheet" helper.
- **Risks:** users will edit locked areas, so rely on the metadata sheet, not the layout; old templates are caught by the version check.
- **Tests:** one test file per rule; a round-trip test (generate → fill → import).
- **Done when:** a bad file is rejected with per-cell messages, and a good one imports exactly.

**T3.4 Reviewing and correcting marks**
*Medium · M · Depends on: T3.3, T1.5*
- **Solution:** a marks grid (students × questions) with an absent flag. Allow cell edits that require a reason and are audited, or allow corrections only by re-uploading (Q11). Calculations based on edited marks are flagged as out of date.
- **Tests:** an edit flags dependent calculations and writes an audit row.
- **Done when:** a teacher can view and correct any mark with a traceable reason.

### Phase 4 — Attainment engine v2 and reports (design in §10)

**T4.1 Attainment settings**
*High · M · Depends on: §16 answers*
- **Problem / evidence:** B-11, B-12; there are no attainment levels, targets or stated policies.
- **Solution:**
  - An `attainment_configs` table layered institution → program → course → class. It holds:
    - the threshold %;
    - level bands (for example, level 3 if at least 70% of students pass the threshold);
    - the absent policy (exclude, or count as zero);
    - the optional-question policy (attempted only, or best k);
    - the multi-CO policy (full weight to each CO, or split);
    - rounding;
    - the CO→PO method;
    - direct/indirect weights;
    - assessment weights, seeded from the CP's assessment scheme.
  - A settings screen for coordinators.
  - Every calculation stores a snapshot of the settings.
- **Tests:** layering precedence (class overrides course, and so on).
- **Done when:** no attainment constant remains in code.

**T4.2 Calculation engine v2**
*High · L · Depends on: T4.1, T3.3*
- **Solution:**
  - Pure functions using exact decimal arithmetic, rounding only for display.
  - Handles optional questions and absent students.
  - Adds per-question average marks (BE-002), CO % and level, and PO/PSO attainment via the mapping strengths.
  - Adds a class-level rollup across assessments.
  - A failed run is saved as FAILED with a reason instead of returning 500.
  - Records the engine version and input hash, with a re-run check.
- **Files:** a new `modules/attainment/engine.py`, `services/attainment_calc_service.py`.
- **Risks:** results will differ from v1; keep v1 selectable to compare, and write down what changed.
- **Tests:**
  - Hand-calculated examples.
  - Property tests: results stay between 0 and 100, reordering students doesn't change them, and raising a mark never lowers them.
  - Matches v1 wherever the policies are the same.
- **Done when:** the same inputs always give the same outputs, and every value can be traced to its inputs.

**T4.3 Attainment workbook (.xlsx)**
*High · L · Depends on: T4.2*
- **Solution:** the §10 sheets with live formulas, a question×CO matrix, a settings sheet and an audit sheet. CI recalculates the workbook in LibreOffice headless and compares it with the engine's results.
- **Tests:** formula results match the engine within 0.01; the sheet structure matches a stored snapshot.
- **Done when:** an auditor can change one mark in the workbook and see the CO and PO values update consistently.

**T4.4 Report workflow**
*Medium · M · Depends on: T4.3, T1.3, T1.4*
- **Solution:**
  - Report types: per-assessment attainment, class/course final, and the NBA data-collection workbook filled from real roster and marks data (needs the template file, Q12).
  - Reports are generated in the background, stored, versioned and listed with a download history.
  - "Regenerate" creates a new version.
- **Done when:** reports are listed per calculation and class with who generated them and when, and downloads use signed URLs.

**T4.5 Class and course rollups and dashboards**
*Medium · L · Depends on: T4.2*
- **Solution:**
  - `GET /classes/{id}/attainment-summary` returns CO and PO values per assessment and combined.
  - Add a course overview, replace the empty-state charts, and add a dashboard summary endpoint (fixes the N+1 loading, BE-004).
- **Done when:** the class charts show real values, each linking to the calculations behind it.

**T4.6 Calculation trace screen**
*Medium · M · Depends on: T4.2*
- **Solution:**
  - Click a CO to see the questions that feed it.
  - Click a question to see its counts, its threshold and the student list.
  - Show the settings, versions and warnings used, and allow comparing two calculations.
- **Done when:** every displayed % can be traced to raw marks in three clicks or fewer.

### Phase 5 — Hardening and operations (details in §13–14)

Deployment (T5.4) is deliberately the last task in the plan.

**T5.1 Upload hardening**
*Medium · M*
- **Problem / evidence:** S-04, S-05.
- **Solution:**
  - Check file signatures, not just extensions.
  - Cap the uncompressed size of `.xlsx` files (inspect their zip entries) and the page count of PDFs.
  - Parse inside the worker with time and memory limits, and sanitize filenames.
  - Rate-limit uploads and jobs per user (e.g. `slowapi`).
- **Tests:** a set of malicious sample files.

**T5.2 Privacy and retention**
*Medium · S*
- **Problem / evidence:** S-09.
- **Solution:**
  - List every personal-data field and set retention periods for source files and reports.
  - Allow export and deletion per class.
  - Never send student data to the LLM (it isn't today).
  - Keep access logs, and review compliance with India's DPDP Act 2023 (Q14).

**T5.3 Performance**
*Low · M*
- **Problem / evidence:** BE-004 (the N+1 dashboard load); no pagination.
- **Solution:**
  - Add pagination and indexes for the new query paths.
  - Load-test 300 students × 40 questions × 10 assessments.

**T5.4 Deployment and monitoring**
*Low · M · the last task in the plan*
- **Problem / evidence:** B-19, S-07, S-11; there's no deployment setup.
- **Solution:**
  - Dockerfiles for the API, the worker and the web app, plus a local Docker Compose setup.
  - Staging and production environments, with migrations as a deploy step.
  - Health endpoints and JSON logs with request IDs, never document text.
  - Sentry and job metrics (see §14).

---

## 8. Human-in-the-loop CP/QP extraction workflow

**Workflow:**
1. **Upload.** The file is stored, a job is queued, and the UI shows progress.
2. **Extraction.** The result is saved as a **DRAFT** version, with each field recording its method (table, regex, LLM), page, source text and confidence.
3. **Review.** Everything is editable, drafts autosave, and validation runs continuously.
4. **Decision.** **Approve** is possible only with zero blocking errors; each warning needs a note. **Reject** needs a reason and offers re-extract, enter manually, or upload a different file.
5. **After approval.** The version is locked. Changes go through "Create revision", which makes a new DRAFT; approving it marks the old version SUPERSEDED.

**CP review screen:**
- **Left:** a PDF viewer that jumps to the source page when you click a field's source badge.
- **Right, tabs:**
  - Metadata.
  - COs: code, description, order.
  - POs and PSOs.
  - CO×PO/PSO grid: each cell is –, 1, 2 or 3, color-coded, with bulk fill for a row or column.
  - Assessment scheme: tool, weight, rules.
- **On every field:** a source badge (Table p.4, AI, Regex, or "Edited by X"), the original value on hover, "Reset to extracted", and a diff from the previous version.

**QP review screen:**
- **Question table:**
  - Question number, text (expandable), marks and section.
  - Parent/child indentation for sub-questions.
  - Optional-question group (the group's "attempt k of n" rule is set once).
  - CO multi-select, limited to the approved CP.
  - Optional Bloom's level.
- **Row actions:** add, split, merge, delete, reorder, and assign a CO to several selected rows at once.
- **Totals bar:** compulsory marks plus the best k from each optional group, compared with the assessment's total marks.
- Rows without a CO are highlighted.

**Validation rules** (the backend is authoritative):

| Scope | Blocking | Warning (needs a note) |
|---|---|---|
| CP | At least one CO; CO/PO/PSO codes unique and well-formed; every CO has a description; mapping strengths are 1–3; every mapping points to an existing CO and PO/PSO | A CO with no PO mapping; PO list isn't PO1–PO12; the extracted course code differs from `Course.code`; the extracted year differs from the class's year; no PSOs |
| QP | At least one question; question numbers unique; marks above 0; every scorable question has at least one CO that exists in the approved CP; a parent and its sub-parts aren't both scorable; each optional group has its k-of-n rule | Total marks differ from the assessment's total (can be overridden with a reason); marks in steps other than 0.5; one CO holds more than 60% of the marks |

**API:** listed in §11. All writes use `If-Match` with a version number, so conflicting edits return 409 and the UI asks the user to reload and merge.

**What happens downstream:**
- **A CP is revised after questions were approved:** the question set is marked "needs re-approval". CO tags carry over automatically where the codes still exist; removed codes are flagged.
- **Existing calculations:** they stay valid but show a "based on a superseded version" banner with a "Recalculate" button.

**Measuring the AI:** store the difference between each extracted value and its approved value, to track how often each field needs correcting. That feeds prompt improvements and a growing set of reviewed documents for testing (with consent).

**Edge cases:**
- **Scanned PDF:** OCR, or enter manually.
- **No mapping table found:** the grid starts empty, which is a blocking error until filled.
- **"CO-1" vs "CO1":** normalize to one form.
- **Checkmarks instead of strengths:** default to 2, flagged as a warning.
- **Multi-set papers:** see Q5.
- **Word documents:** convert them first.
- **Duplicate question numbers from the LLM:** flagged as a blocking error.
- **Extraction times out:** mark it FAILED and offer manual entry.
- **The same file uploaded twice:** warn, using its hash.

---

## 9. Excel template and marks-processing workflow

**Workflow:**
1. The question set is APPROVED.
2. The teacher downloads the template.
3. They fill it in and upload it.
4. A dry-run check produces a validation report.
5. They fix and re-upload, or confirm.
6. The upload is committed and linked to the question-set version and the file's hash.

**Template layout:** `AttainX_<CourseCode>_<Class>_<Assessment>_QSv<n>.xlsx`

| Sheet | Contents |
|---|---|
| `Instructions` (locked) | Steps, the meaning of blank vs AB vs 0, allowed decimal steps, how optional questions work, and "don't insert or remove columns" |
| `Marks` | **Row 1:** assessment details (locked).<br>**Row 2:** question labels, exactly the approved numbers.<br>**Row 3:** CO tags.<br>**Row 4:** max marks.<br>**Row 5:** optional-group labels.<br>**Rows 6+:** Student ID and Name (pre-filled from the roster, locked), a Status dropdown (P/AB), one marks column per question, and a Total column (formula, locked).<br>Each marks cell accepts only a decimal from 0 to max. Out-of-range or blank-while-present cells are highlighted, and each column header shows an input hint. The sheet is protected against accidental edits; this is not a security measure. |
| `_meta` (very hidden) | Template ID, assessment ID, question set ID and version, the question UUIDs in column order, when it was generated, and an HMAC signature of these values made with a server secret |

**Upload checks**, all reported together rather than stopping at the first:

| Level | Rule | Example message |
|---|---|---|
| File | `.xlsx` within the size limits | "Only .xlsx files are accepted. Download the template from the Marks step." |
| File | `_meta` sheet present and signature valid | "This file isn't an AttainX template (or its hidden sheet was changed). Download a fresh template." |
| File | Template belongs to this assessment | "This template belongs to 'DBMS MT-2 / TE-A', not 'MT-1 / TE-A'." |
| File | Question-set version is the current approved one | "The question paper was revised after this template was downloaded (v2 → v3). Download the new template; your marks can be pasted in." |
| File | Header rows unchanged | "Row 2, column F should be 'Q2(b)' but reads 'Q2b'. Don't edit header rows." |
| Row | Student ID present, unique and on the roster | "Row 14: student ID 70022100431 appears twice (rows 9 and 14)." / "Row 20: ID 7002219 isn't on the class roster." (warning; option to add) |
| Row | Status value valid; an AB row has no marks | "Row 11: marked AB but has marks in D11:F11." |
| Cell | Must be a number, blank or AB | "Cell E7: 'ten' isn't a number." |
| Cell | Between 0 and the question's max | "Cell F12: 12 exceeds Q2(b)'s maximum of 10." |
| Cell | Allowed step (configurable) | "Cell G5: 3.25 — marks must be in steps of 0.5." |
| Optional group | Attempted count ≤ k | "Row 18: attempted 3 questions in group 'Any 2 of Q4–Q6'." (error, or best-k per policy) |
| Completeness | Present students with every mark blank; roster students missing from the file | Warning, e.g. "5 roster students aren't in the file." |

**Response format:** `{severity, sheet, cell, row, student_id, question_no, code, message, hint}`. The UI shows a filterable table; an annotated copy of the workbook (problem cells highlighted, with comments) can be downloaded.

**Blank vs zero vs AB:** **blank** means not attempted, and is excluded when it belongs to an optional question; **0** means attempted and scored zero; **AB** means absent. What happens to absent students is set by the absent policy in the attainment settings (Q3).

**Legacy sheets:** an admin-only "convert an existing sheet into the template" helper reuses the hardened heuristic parser from T0.5. Its output must pass the same validation.

---

## 10. Report and attainment generation plan

**Workflow:**
1. The calculation completes.
2. "Generate report" queues a job; the workbook is saved in storage and the Report row records its type, version, who generated it, the calculation's input hash and the file's hash.
3. The report list is shown on the assessment and class pages. Downloads use signed URLs, and "Regenerate" creates a new version.

**Attainment workbook sheets** (formulas are live, so the calculation is visible to auditors):

| # | Sheet | Contents and key formulas |
|---|---|---|
| 1 | Cover | Course, class, academic year, assessment(s); CP and QP versions with who approved them and when; the marks file's name and hash; engine version; input hash; who generated it and when |
| 2 | Config | Threshold % (B2), level bands (B3–B5), absent, optional-question and multi-CO policies, CO→PO method, weights. All formulas refer to these cells. |
| 3 | COs & Mapping | CO, PO and PSO descriptions; the CO×PO/PSO strength grid (1–3), color-coded |
| 4 | Question Paper | Question, text, max marks, section, optional group, COs |
| 5 | QMap | Question × CO matrix of 1s and 0s. This avoids fragile text search, where "CO1" would also match "CO10". |
| 6 | Raw Marks | Students × questions exactly as imported, with status |
| 7 | Question Analysis | Threshold `=C5*Config!$B$2/100`<br>Attempted `=COUNT(Marks!E$6:E$305)`<br>Passed `=COUNTIF(Marks!E$6:E$305,">="&D5)`<br>% `=IF(E5=0,"",F5/E5*100)`<br>Average `=AVERAGE(...)` |
| 8 | CO Attainment | % `=SUMPRODUCT(QMap!C$5:C$44,QA!$G$5:$G$44,QA!$C$5:$C$44)/SUMPRODUCT(QMap!C$5:C$44,QA!$C$5:$C$44)`<br>Level `=IF(B5>=Config!$B$5,3,IF(B5>=Config!$B$4,2,IF(B5>=Config!$B$3,1,0)))`<br>Target met: yes/no |
| 9 | PO/PSO Attainment | `=IFERROR(SUMPRODUCT(Map!C$5:C$10,CO!$D$5:$D$10)/SUM(Map!C$5:C$10),"–")`, the strength-weighted CO level, assuming the method chosen in Q4 |
| 10 | Course rollup (class reports only) | Weight of each assessment, combined direct CO attainment, indirect attainment (course exit survey), and the weighted final CO and PO values |
| 11 | Audit | Calculation ID; warnings; excluded questions and students with reasons; overrides with who made them and why; review and approval log |

**Checking the formulas:** openpyxl writes formulas but not their computed values. CI therefore recalculates each workbook in LibreOffice headless and checks that every formula result matches the engine within 0.01. The engine stays the source of truth for the UI, and the workbook is the source for auditors.

**NBA 12-sheet workbook:** the per-student roster now exists, so fill `generate_nba_workbook` with real data after getting `NBA_Data_Collection_Template_DLD_DJ.xlsx` (Q12). Lab, assignment and survey sheets stay empty until their data sources exist.

---

## 11. Database, API and frontend changes

**Database:** new tables:
- `users`
- `class_members` (or `courses.owner_id`)
- `jobs`
- `question_sets`
- `audit_log`
- `attainment_configs`
- `po_attainment` (calculation, PO/PSO, value, level)
- `class_attainment_rollups`

**Database: changed tables:**

| Table | Changes |
|---|---|
| `course_policies` | `version_no`, `status` (DRAFT, IN_REVIEW, APPROVED, REJECTED, SUPERSEDED), `approved_by`, `approved_at`, `review_note`, `source`, `copied_from_id`, `row_version`; partial unique index allowing only one APPROVED per class |
| CO, PO, PSO, mapping, question rows | `provenance` JSONB, `edited_by`, `edited_at` |
| `questions` | `question_set_id`; unique `(question_set_id, question_no)` |
| `marks_uploads` | `question_set_id`, `template_version`, `file_hash` (now actually written); status becomes an enum |
| `students` | `status` (ACTIVE, DETAINED, DROPPED) |
| `documents` | `storage_path` always set; `uploaded_by` |
| `attainment_calculations` | `course_policy_id`, `question_set_id`, `config_snapshot`, `input_hash`, `engine_version`, FAILED status plus an error |
| `co_attainment` | `level`, `target_met` |
| `question_attainment` | `average_marks` |
| `reports` | `kind`, `version`, `generated_by`, `input_hash` |
| `classes`, `assessments` | `archived_at` |

**API: new endpoints:**
- `/auth/*` and `/me`.
- `GET /jobs/{id}`.
- **CP review:**
  - `PATCH /course-policies/{id}` for metadata.
  - `POST`, `PATCH`, `DELETE` on `…/course-outcomes|program-outcomes|psos/{rowId}`.
  - `PUT …/mappings` for the whole grid.
  - `POST …/validate|approve|reject|revise|copy`.
  - `GET …/source` (signed URL), `GET …/audit`, `GET …/versions`.
- **Question sets:**
  - `POST /assessments/{id}/question-sets`: upload, returns a job.
  - `GET /question-sets/{id}`.
  - `POST`, `PATCH`, `DELETE` on questions, plus `PUT …/questions` for bulk edits.
  - `validate`, `approve`, `reject`, `revise`.
  - `GET /question-sets/{id}/marks-template.xlsx`.
- **Marks:**
  - `POST /assessments/{id}/marks-uploads?dry_run=true`, then commit.
  - `GET /marks-uploads/{id}/marks` for the grid; `PATCH` for corrections, each with a reason.
- **Roster:** `GET`, `POST`, `PATCH` on `/classes/{id}/students`, plus `…/students/import` and a roster template.
- **Settings:** `GET` and `PUT` on `/classes/{id}/attainment-config`.
- **Rollups and dashboard:** `GET /classes/{id}/attainment-summary` and `GET /dashboard`.
- **Reports:**
  - `POST /classes/{id}/reports` for course-level reports.
  - `GET /reports?calculation_id=…`.
  - Report downloads through signed URLs.

**API: changes to existing endpoints:**
- CP/QP uploads return `202 {job_id}`.
- Numbers are returned as numbers, with one error format.
- Update endpoints change only the fields sent.
- List endpoints are paginated.
- Every route requires a logged-in user.

**API: removals:** the legacy endpoints `/extract`, `/attainment` and `/attainment/report`.

**Frontend:**
- **Libraries:** TanStack Query, with types generated from OpenAPI.
- **Auth:** an auth provider, a login page and a middleware route guard.
- **Class page:**
  - a Course Policy panel with status, upload, review link and history;
  - a Roster tab;
  - real charts.
- **Assessment workspace** as a four-step flow:
  1. Question paper: upload, extract, review, approve.
  2. Marks: download template, upload, validation report, confirm.
  3. Calculate: settings summary, run.
  4. Results and reports: history, trace, downloads.
- **New screens:** CP review, QP review, marks grid, calculation trace, settings (coordinators), report list.
- **Shared components:** a `JobProgress` component and a `ValidationReport` table.
- **Removals:** the mock data, the Quiz dialog, and the made-up defaults.

---

## 12. Testing and quality-assurance strategy

| Layer | What to test | How |
|---|---|---|
| Unit | Engine v2, the question-ID normalizer, the template validator (one test per rule), strength normalization, the state machine | pytest, `hypothesis` property tests (results stay between 0 and 100, reordering students changes nothing, a higher mark never lowers a result), hand-calculated examples |
| Regression | Every reproduced bug in §4 (B-01 to B-10, B-18) | Small test workbooks and requests, run in CI |
| Extraction | CP/QP on each sample document | Recorded LLM responses for repeatable CI runs; a nightly live-LLM run measuring accuracy per field against reviewed reference outputs |
| Integration | Routes, services and a real Postgres | TestClient plus a Postgres service container; `alembic upgrade head` from empty *and* from the previous version; `alembic check` for drift |
| Contract | Backend OpenAPI vs frontend types | Generate TypeScript types in CI and fail on differences (this would have caught B-07) |
| Permissions | Every endpoint × every role | A table-driven test matrix |
| Excel output | Template and report workbooks | Structure snapshots; recalculate in LibreOffice headless and compare with the engine |
| End-to-end | A teacher's full flow | Playwright with the fake LLM provider: create class → CP review → approve → QP review → template → upload → calculate → download |
| Security | Uploads, permissions, rate limits | A malicious-file set; `pip-audit` and `npm audit` in CI |
| Performance | Large class and dashboards | 300 × 40 × 10 dataset; p95 latency targets |
| User acceptance | Real faculty using real documents | Agreed accuracy thresholds and a sign-off checklist per phase |

Move the existing ad-hoc scripts into `backend/tests` and replace their hardcoded paths with fixtures. Keep test data synthetic or redacted.

---

## 13. Security and access-control plan

1. **Login:** Supabase Auth; FastAPI verifies the JWT (issuer, audience, expiry) against Supabase's keys. Remove the API key.
2. **Roles:**
   - **ADMIN:** users and institution settings.
   - **COORDINATOR:** program settings; can approve and view all classes in their program.
   - **FACULTY:** their own courses and classes.
   - **VIEWER:** read-only (e.g. auditors).
   - Whether faculty approve their own documents or a coordinator does is Q2.
3. **Enforcement:** checks in the service layer on every query; turn on Postgres Row Level Security as a second layer if the Supabase client is ever used from the browser (S-10). Return 404 for resources outside the user's scope so IDs can't be probed.
4. **Secrets:** keep everything server-side; never use `NEXT_PUBLIC_*` for secrets; separate keys per environment; rotate them.
5. **Uploads:** as T5.1, including parsing inside the sandboxed worker.
6. **LLM safety:** only document text is sent, never student data. Prompts treat document content as data; output is checked against a schema and always reviewed by a person. Log the model and prompt version, never full content.
7. **Personal data:** keep a data inventory, collect only what's needed, set retention, log access, and support export and delete per class (DPDP Act 2023).
8. **Audit log:** append-only and kept for the accreditation period.
9. **Web security:** CSP, HSTS, `X-Content-Type-Options`, strict production CORS origins, and cookies set to `SameSite` if cookie sessions are used.
10. **Supply chain:** pinned dependencies, Dependabot, `pip-audit` and `npm audit` blocking on high severity.

---

## 14. Deployment and monitoring considerations

**Today:** development only. CORS allows only localhost, the API launches Ollama itself, reports go to local disk, and there are no containers or CI.

**Target setup:**
- **Web app:** Vercel or a Node container.
- **API:** a container running uvicorn/gunicorn, with no GPU.
- **Worker:** a container on a GPU host, next to Ollama, handling one job at a time.
- **Database:** Postgres on Supabase, with point-in-time recovery turned on.
- **Files:** Supabase Storage.
- **Environments:** staging and production.

**Deploying:**
- CI builds images, then migrations run as their own step before the new version starts.
- Alembic migrations are written to be backward-compatible (expand, then contract).
- The UI shows an "LLM offline" state instead of failing.

**Health checks:**
- `/health/live`
- `/health/ready`, checking the DB, storage and the LLM separately.
- Queue depth and age of the oldest job.

**Monitoring:**
- JSON logs with request and job IDs, and no document or personal text.
- Sentry for both frontend and backend.

**Metrics:**
- Extraction time and failure rate.
- How often reviewers correct each field.
- Template rejection reasons.
- Calculation failures.
- p95 latency.

**Alerts:** job failure spikes, a stuck queue, DB errors, disk or storage errors.

**Capacity:** qwen2.5:7b on a 4 GB GPU takes minutes per CP, so assume a queue and show position and progress in the UI. If local-only isn't required (Q13), a hosted model for CP/QP text only (no student data) would cut this to seconds.

**Backups and recovery:** point-in-time recovery for the database, a lifecycle policy for stored files, and a documented restore drill.

---

## 15. Prioritized backlog

| # | Task | Priority | Size | Depends on |
|---|---|---|---|---|
| 1 | T0.2 Non-blocking extraction; Ollama optional at startup | Critical | S | — |
| 2 | T0.3 Error handling and API contract (fixes NaN%) | Critical | M | — |
| 3 | T0.5 Stop marks import losing data | Critical | M | T0.1 |
| 4 | T0.4 One question set per assessment | Critical | M | T0.3 |
| 5 | T0.1 Reproducible environment | High | S | — |
| 6 | T0.9 Lock down legacy endpoints and API key | High | S | — |
| 7 | T0.10 Test harness and CI | High | M | T0.1 |
| 8 | T0.6 Correct reports | High | M | T0.3 |
| 9 | T0.7 Stop showing fake data | High | M | T0.3, T0.4 |
| 10 | T0.8 Class, CP and delete lifecycle | High | M | T0.3 |
| 11 | T1.1 Login and ownership | Critical | L | Q1, Q2 |
| 12 | T1.2 Versioned artifacts and provenance | Critical | L | T0.4, T0.10 |
| 13 | T1.4 Source file storage | High | M | T1.1 |
| 14 | T1.3 Background extraction jobs | High | L | T0.2, T1.4 |
| 15 | T1.5 Audit log | High | M | T1.1 |
| 16 | T2.1 Review, edit and approve APIs | Critical | L | T1.2, T1.5 |
| 17 | T2.4 Workflow gates | Critical | M | T2.1 |
| 18 | T2.2 CP review screen | High | L | T2.1, T1.4 |
| 19 | T2.3 QP review screen | High | L | T2.1 |
| 20 | T3.1 Student roster | High | M | T1.1 |
| 21 | T3.2 Template generator | High | M | T2.4, T3.1 |
| 22 | T3.3 Template validator and dry-run import | Critical | L | T3.2 |
| 23 | T4.1 Attainment settings | High | M | §16 answers |
| 24 | T4.2 Calculation engine v2 | High | L | T4.1, T3.3 |
| 25 | T4.3 Attainment workbook | High | L | T4.2 |
| 26 | T2.5 Manual entry, revisions and CP reuse | Medium | M | T2.1 |
| 27 | T2.6 More robust extraction | Medium | L | T1.3 |
| 28 | T3.4 Reviewing and correcting marks | Medium | M | T3.3, T1.5 |
| 29 | T4.4 Report workflow | Medium | M | T4.3, T1.3, T1.4 |
| 30 | T4.5 Rollups and dashboards | Medium | L | T4.2 |
| 31 | T4.6 Calculation trace screen | Medium | M | T4.2 |
| 32 | T5.1 Upload hardening | Medium | M | T1.3 |
| 33 | T5.2 Privacy and retention | Medium | S | T1.4 |
| 34 | T0.11 Repo hygiene | Low | S | T0.10 |
| 35 | T5.3 Performance | Low | M | T4.5 |
| 36 | T5.4 Deployment and monitoring | Low | M | T0.10 |

Rows are sorted by recommended order, not strictly by priority.

**Running work in parallel:**
- T1.1 (login) can start alongside Phase 0.
- T3.1 (roster) can start once T1.1 lands.
- The §16 methodology answers should be collected now, since T4.1 depends on them.
- Deployment (T5.4) is intentionally the last task; until then the app runs locally only.
- If this goes beyond localhost before T1.1 is done, T0.9 becomes Critical.

---

## 16. Questions and decisions needed

**How attainment is calculated** (these block T4.1 and T4.2):
1. **Q3 – Threshold and levels.** Is 40% of max marks the institution's rule? What are the level bands (e.g. L1/L2/L3 at 50/60/70% of students)? Is the target the same for every CO? How should absent students be treated: excluded (today) or counted as zero?
2. **Q4 – CO→PO formula.** Strength-weighted average of CO levels, Σ(strength × CO level) / Σ strength, or something else? Should a question tagged with several COs give full weight to each (today) or split it?
3. **Q6 – Combining assessments.** Weights from the CP's assessment scheme? How is the end-semester exam handled, since it usually has no question-level marks? Direct/indirect split (e.g. 80/20), and is a course exit survey in scope now?
4. **Q7 – Marks-only assessments** (Project, Presentation…). Map the whole assessment to a set of COs chosen by the teacher, or leave them out of attainment?
5. **Q8 – Optional questions.** If a student attempts more than allowed: take the best k, the first k, or reject the row?

**Workflow and roles:**
1. **Q1 – Tenancy.** One shared department view, or does each teacher see only their own courses? Multiple institutions?
2. **Q2 – Approvals.** Does the teacher approve their own CP/QP, or must a coordinator/HOD approve? Is a second reviewer needed?
3. **Q5 – Multi-set papers** (Set A/B/C). Different students sit different sets. Model one question set per paper set, with a "Set" column in the marks template?
4. **Q10 – Sharing a CP.** One CP per course and year shared by all divisions (copy or link), or per class as today?
5. **Q11 – Correcting marks.** In-app cell edits with a reason, or only by re-uploading?

**Data:**
1. **Q9 – Student IDs.** Is the SAP ID the canonical identifier, and what's its format? Should a student be one record across courses (a global table) or one per class as today?
2. **Q12 – NBA template.** Can you add `NBA_Data_Collection_Template_DLD_DJ.xlsx` and the scope addendum to the repo? Must reports match that layout exactly?
3. **Q14 – Retention and privacy.** How long must source files, marks and reports be kept? Any rules on where data is stored (Supabase region)?

**Scope and infrastructure:**
1. **Q13 – LLM.** Is local-only Ollama required (privacy or cost), or may CP/QP text (no student data) go to a hosted model? What GPU will the deployed system have?
2. **Q15 – File formats.** Is `.xls` still needed? Must DOCX question papers be supported now?
3. **Q16 – Legacy endpoints.** Can `/extract`, `/attainment` and `/attainment/report` be deleted?
4. **Q17 – Existing Supabase data.** Is it real or test data? This decides whether the T0.4 and T1.2 migrations need careful data migration or can reset.
