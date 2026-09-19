# Manav's Work Log — AttainX / CO-PO Mapping

A detailed record of everything done across two work sessions on this repo: (1) a full backend audit remediation, and (2) a full frontend↔backend integration. Written so someone with zero context on this session can understand what the system does, what was broken, what was fixed, and what's still open.

---

## Part 0 — What this project is

**AttainX** (CO-PO Mapping) is a tool for college teachers to compute **CO/PO attainment** — a standard academic accreditation metric (used for NBA/NAAC-style accreditation in Indian engineering colleges) that measures how well students achieved a course's stated learning outcomes.

The workflow a teacher goes through, conceptually:

1. Create a **Course** (e.g. "Database Management Systems", code `CS401`) and a **Class** (one academic-year offering of that course, e.g. "TE-COMP-A, 2024-25").
2. Upload the class's **Course Policy** — a PDF describing the course's Course Outcomes (COs), the program's Program Outcomes (POs) and Program-Specific Outcomes (PSOs), and a mapping table of how strongly each CO supports each PO/PSO (High/Medium/Low, or 3/2/1).
3. Create an **Assessment** (a Mid-Term, Quiz, Project, etc.) under that class.
4. Upload the assessment's **Question Paper** (PDF) — each question gets tagged with which CO(s) it tests.
5. Upload the assessment's **Student Marks** (Excel) — per-student, per-question marks.
6. The system computes **attainment**: for each question, what % of students scored above a threshold (40% of that question's max marks); then for each CO, a weighted average of its questions' attainment.
7. Generate a formatted **Excel report** of the results.

Two halves of the codebase implement this:
- **`backend/`** — a FastAPI service with a Postgres (Supabase) database, and local AI extraction (Ollama running `qwen2.5:7b`) that reads the CP/QP PDFs and turns them into structured data.
- **`frontend/`** — a Next.js app (the teacher-facing UI) for managing courses/classes/assessments and running this workflow.

---

## Part 1 — How the backend actually works

### 1.1 Two generations of backend code, side by side

The backend has **two parallel systems** living in the same codebase:

- **Legacy, stateless routes** in `backend/main.py` (`POST /extract`, `POST /attainment`, `GET /attainment/report`) — these run the whole CP+QP+Marks pipeline in one request, in memory, and write a report to a single shared file (`output/Attainment_Report.xlsx`) that gets overwritten every time anyone calls them. Nothing is saved to the database. These predate the persistence layer below and were left in place, unauthenticated, as-is (see "left alone" items further down).
- **The real, persistent API** under `/api/v1/*` (`backend/routes/*.py`) — this is the one the frontend now actually uses. Every step (Course Policy, Questions, Marks, Attainment Calculation, Report) is its own database-backed resource with its own endpoint, and nothing is ever silently overwritten — e.g. re-uploading a Course Policy creates a **new** row, preserving the old one; re-running attainment creates a **new** `AttainmentCalculation`, never mutating a previous result.

### 1.2 The extraction pipeline

Both CP (Course Policy) and QP (Question Paper) extraction work the same way:

```
PDF bytes → extract raw text/tables → build a prompt → send to local Ollama (qwen2.5:7b)
          → LLM returns JSON → validate the JSON's shape/completeness → return structured data
```

This lives in `backend/modules/cp/` and `backend/modules/qp/` respectively, each with their own `llm_client.py` (a thin wrapper around Ollama's `/api/chat` endpoint), their own prompt files, and their own validators. Marks extraction (`backend/modules/marks/`) is different — it's pure Excel parsing (via `pandas`/openpyxl-style header detection), no AI involved, since marks are already structured data.

The **attainment calculation itself** (`backend/modules/attainment/attainment_service.py`) is deterministic, no AI: match each marks-workbook column to a persisted Question (by normalizing question numbers like `"Q1(a)"` → `"q1(a)"`), compute the 40%-threshold pass rate per question, then a max-marks-weighted average per CO.

### 1.3 Persistence layer — one service module per domain

`backend/services/*.py` — each file owns one piece of the domain and is the only thing routes are allowed to import from:

| Service | Owns |
|---|---|
| `course_service.py` | Courses (the subject itself, e.g. "CS401") |
| `class_service.py` | Classes (one academic-year offering of a course) |
| `course_policy_service.py` | Uploading a CP PDF → persisting COs/POs/PSOs/mappings |
| `question_service.py` | Uploading a QP PDF → persisting Questions + their CO mappings |
| `marks_upload_service.py` | Uploading a marks workbook → persisting Students + per-student marks |
| `attainment_calc_service.py` | Running the actual attainment algorithm against persisted data |
| `report_service.py` | Generating + storing the `.xlsx` report file for one calculation |
| `student_service.py` | Read-only student listing (students are created implicitly by marks upload — there's no "add student" endpoint) |

Every route follows the same pattern: parse input → call one service function → the service raises a typed `ServiceError` subclass (`NotFoundError`, `ConflictError`, `OwnershipMismatchError`, `PayloadTooLargeError`, etc. — see `services/errors.py`) on failure → `main.py` has one central exception handler that turns each error type into the right HTTP status code and a `{"error": {"type", "message"}}` body, so no route ever leaks a raw stack trace or database error to the client.

### 1.4 The data model

Everything is UUID-keyed (`uuid.uuid4()`, client-generated, not auto-increment). The important relationships:

```
Course ──< Class ──< CoursePolicy ──< CourseOutcome
                  │                ├< ProgramOutcome
                  │                ├< ProgramSpecificOutcome
                  │                └< COPOMapping (CO → PO/PSO, strength 1-3)
                  │
                  ├< Assessment ──< Question ──< QuestionCOMapping (Question → CO, many-to-many)
                  │              ├< MarksUpload ──< StudentMark
                  │              ├< AttainmentCalculation ──< QuestionAttainment
                  │              │                        └< COAttainment
                  │              └< Report
                  │
                  └< Student
```

A few deliberate design choices worth knowing about:
- A `CoursePolicy` is never overwritten — every upload is a new row, so historical CP versions survive.
- `Question.class_id` and `CourseOutcome.class_id` are **denormalized** (copied down from their parent) specifically so that `QuestionCOMapping` can enforce, via a composite foreign key, that a Question can only ever be mapped to a CO from the *same class* — this cross-class mixing is made structurally impossible by the database, not just checked in application code.
- `StudentMark.marks` is nullable and that's meaningful: `NULL` means "no mark recorded," `0` means "scored zero." The pipeline is careful never to conflate the two.

---

## Part 2 — Session 1: Full backend audit remediation

### 2.1 Starting point

A 58-item audit (`AUDIT.md`) of the whole codebase existed already, covering everything from crash bugs to missing auth to dead code. The task was: verify the audit against the *current* code (it was a few days old and, it turned out, already partly stale), fix what was real, and scope out the frontend/architecture-level items for a separate pass. **17 concrete fixes** were made, all backend-only (frontend was explicitly excluded from this pass).

### 2.2 What the audit got wrong (verified, not just trusted)

Before fixing anything, every claim was re-checked against the live code, and three turned out to be inaccurate:
- `backend/.env` was claimed to be committed with a live database password. It was actually `.gitignore`d, and `git log --all` showed it had **never** been committed — not an exposure.
- `backend/database.py` was claimed to crash with an unhelpful error if `DATABASE_URL` is missing. It already raised a clear `RuntimeError("DATABASE_URL is not set. Define it in backend/.env.")`.
- The CP-strength crash bug (`int(strength)` on a `"H"/"M"/"L"` string) was real, but the *stated cause* was wrong — the LLM prompt actually instructs the model to output integers 1/2/3, not letters. The real, deeper bug (found by reading the actual code, not the audit) was that `report_generator.py`'s cell-coloring function only ever matched the letter notation, so it silently never colored any cells even when the LLM behaved correctly — see 2.3 below.

### 2.3 Correctness bugs fixed

**Shared strength normalizer** (the most important fix). A new `normalize_strength()` function in `services/file_utils.py` accepts int, numeric string, or `"H"/"M"/"L"` (any case) and returns `1`/`2`/`3`, or `None` if unrecognized:
- Used in `course_policy_service.py` to replace the crash-prone `int(strength)` — an unrecognized value is now reported back in the upload's validation response instead of blowing up the whole request.
- Used to fix `report_generator.py`'s `_strength_fill()`, which colors CO-PO mapping cells in the generated Excel report. It previously only matched `"H"/"M"/"L"` strings — so for the LLM's actual (integer) output, cells were **never colored**, despite the sheet's own legend claiming they would be. This is a bug the original audit never caught, because it only manifests as a rendering no-op, not a crash.

**Dead, division-by-zero-prone code removed.** `calculate_question_attainment`/`calculate_co_attainment` in `modules/marks/marks_service.py` divided by `max_marks` with no zero-guard, and were confirmed unused anywhere in the codebase (the real attainment logic lives entirely in `modules/attainment/attainment_service.py`). Deleted outright, along with the now-unused `pandas`/`BytesIO` imports that only that dead code needed.

**Silent total-failure bug in marks parsing.** When every sheet in an uploaded workbook fails to parse, `marks_service.py` was still returning `"status": "success"` with empty results — the failure was buried. Worse: this fed into a **second**, previously-undiscovered bug in `marks_upload_service.py`, where a failed sheet (no `"validation"` key at all) made `sheet.get("validation", {}).get("valid", True)` default to `True` — so a completely-failed sheet was treated as valid and the upload got marked `"VALIDATED"` instead of `"NEEDS_REVIEW"`. Fixed by attaching a proper `{"valid": False, ...}` block to every failure path, which fixes both symptoms at once via the code that was already checking for it.

**Report generation could orphan files on disk.** `report_service.py` wrote the `.xlsx` file to disk *before* the database transaction committed. If the write failed, nothing rolled it back cleanly (an unhandled `OSError`); if it succeeded but the later commit failed, the file would be orphaned with no DB row. Fixed: the write is now wrapped in `try/except OSError`, raising a new `ReportGenerationError` (mapped to HTTP 500) — since this happens *before* the route's `db.commit()`, a failure here means the already-created DB rows are simply never committed, closing the most common version of this gap.

**Report documents were unattributed.** Every generated report's underlying `Document` row was created with `class_id=None`, meaning it couldn't be traced back to a class. Now set from `calculation.assessment.class_id` (the relationship was already available, just unused).

**PATCH couldn't clear an optional field.** `PATCH /assessments/{id}` with `{"date": null}` was silently ignored — the service had `if value is not None: setattr(...)`, so an explicit null looked identical to "field not sent." Fixed the standard way: the route now calls `body.model_dump(exclude_unset=True)` (only fields the client actually sent are included at all) and the service applies every included value unconditionally, so an explicit null now clears the field while an omitted one is left untouched.

**Cross-module private-function smell.** `_normalize_question_id` (underscore-prefixed, meaning "private, don't import this") was in fact imported across module boundaries by three different files. Renamed to `normalize_question_id` — purely mechanical, no behavior change, just stops the naming from lying about what it is.

**Inefficient student count.** `count_students_for_upload` was pulling every matching student ID into Python just to call `len()` on the list. Changed to a real `COUNT(DISTINCT ...)` at the database level.

### 2.4 Security & configuration hardening

- **Upload size limit.** No route reading an uploaded file (`.read()`) had any size check — a multi-hundred-MB file would be fully buffered into memory before any validation ran, a trivial denial-of-service. Added `read_upload_limited()` (streams in 1MB chunks, aborts the moment a configurable 20MB ceiling is crossed) and applied it at all 5 upload sites (Course Policy, Questions, Marks, plus the two legacy `/extract`/`/attainment` routes).
- **Optional API-key gate.** There was zero authentication anywhere. Added a `require_api_key` FastAPI dependency on the whole `/api/v1/*` router: if the `API_KEY` env var is unset, it's a complete no-op (today's behavior, unchanged); if set, every request must send a matching `X-API-Key` header or get a 401. This is the mechanism the later frontend integration hooks into via `NEXT_PUBLIC_API_KEY`.
- **CORS.** `allow_credentials=True` was set despite nothing in the app using cookie/session auth — a meaningless, slightly misleading flag. Set to `False`.
- **`.env.example`** added, documenting every recognized env var (`DATABASE_URL`, `OLLAMA_MODELS`, `OLLAMA_NUM_CTX`, `API_KEY`) so a new developer isn't left guessing.
- **`OLLAMA_NUM_CTX`** (the LLM's context window size) was hardcoded to `16384` in two separate `llm_client.py` files. Now reads from an env var with that same value as the default.
- **`OUTPUT_DIR`** used a relative path, meaning where reports get written depended on which directory the server process happened to be started from. Now resolved relative to `backend/` itself via `Path(__file__)`.
- **LLM call retry.** A single Ollama connection hiccup or timeout used to fail the entire upload outright. Both `llm_client.py` files now retry once (2-second backoff) before giving up.
- **Startup error message.** The "Ollama isn't ready" error at server boot now actually tells you what to do about it (`ollama pull qwen2.5:7b`, check `OLLAMA_MODELS`), instead of a bare timeout message.

### 2.5 Repo hygiene

`cp_ai_output.json` / `qp_ai_output.json` — debug dumps from the local LLM test scripts (`modules/cp/test_cp_ai.py`, `modules/qp/test_qp_ai.py`) — were tracked in git and kept changing on every local test run (confirmed by an already-dirty `qp_ai_output.json` in the working tree at session start). Untracked from git (local files kept) and `*_ai_output.json` added to `.gitignore`.

### 2.6 Deliberately left alone (and why)

Not everything in the audit was touched — some things were genuinely correct already, and some were explicitly out of scope:
- The two legacy stateless routes (`/extract`, `/attainment`) still exist, unauthenticated, alongside the real `/api/v1/*` API. Whether to deprecate them is a product decision, not a bug fix — left as-is.
- Duplicate `llm_client.py` files (one per cp/qp module, by an existing deliberate-decision comment in the code) — flagged as a safe, easy dedup if ever wanted, not done.
- Full session/JWT authentication was not built — only the opt-in single-secret API key gate described above. A real per-user auth system is a much bigger feature (see BE-001 in Part 4).

---

## Part 3 — Session 2: Full frontend↔backend integration

### 3.1 Starting point

The frontend (Next.js) was **entirely disconnected** from the backend — confirmed via a repo-wide grep for `fetch(`/`axios`/`XMLHttpRequest` returning zero matches anywhere. Every page ran off a single React Context (`DataProvider.tsx`) seeded from static mock JSON files, every button either mutated in-memory arrays or did a fake `setTimeout` pretending to be a network call, and the "Generate Attainment" button was a 1.5-second timer that flipped a status flag and showed a toast — no file was ever actually read, no computation ever ran.

The goal: connect every frontend workflow that already has a real backend counterpart, without redesigning the UI or the backend architecture, and write down (rather than invent) anything genuinely missing on either side.

### 3.2 The one architectural decision that mattered most: how the frontend addresses things in URLs

The frontend routes on human-readable "slugs" in the URL (`/course-slug/class-slug/assessment-slug`), all fabricated client-side (`name.toLowerCase().replace(/\s+/g,'-')`) and never persisted anywhere real. The backend has **no slug concept at all** — everything is a UUID, and the only naturally-unique human string (`Course.code`) isn't wired to any lookup route.

Two ways to reconcile this: build slug support into the backend (new columns, a migration, new lookup endpoints — a real architecture change), or just put the backend's real UUID into the same URL slot the frontend already had, unchanged. **The second option was used.** It required zero backend changes, and it incidentally fixed two real, pre-existing bugs the mock data had been hiding: class slugs collided across different courses in the mock JSON (two different courses both had a class called `"te-comp-a"`, and would have silently shared the exact same assessment list), and assessment URLs silently changed every time an assessment was renamed (since the slug was recomputed live from the name on every render, not stored).

### 3.3 The API client layer

A `frontend/services/` directory already existed as an empty placeholder with a README describing exactly this purpose. Built out as:
- `apiClient.ts` — the shared `fetch` wrapper: JSON GET/POST/PATCH/DELETE, a multipart upload helper, a blob-download helper (needed because the report download must carry an auth header, which a plain `<a href>` link can't do), and parsing of the backend's `{"error": {"type", "message"}}` shape into a typed `ApiError` that every component can catch and display.
- One module per backend domain — `courses.ts`, `classes.ts`, `coursePolicies.ts`, `assessments.ts`, `questions.ts`, `students.ts`, `marksUploads.ts`, `attainment.ts`, `reports.ts` — each exporting TypeScript interfaces that mirror the backend's actual Pydantic schemas field-for-field (checked against the real schema files, not guessed), plus one thin function per endpoint.
- `frontend/.env.local` / `.env.local.example` — `NEXT_PUBLIC_API_BASE_URL` (defaults to `http://127.0.0.1:8000`) and an optional `NEXT_PUBLIC_API_KEY`, which mirrors the backend's opt-in `API_KEY` gate from Session 1 — set one, set the other, they must match.

### 3.4 `DataProvider.tsx` — from mock state to a real data layer

This was the central rewrite. It kept its exact public shape (same action names — `addCourse`, `updateClass`, `deleteAssessment`, etc. — same `Record<string, ...>` structures) specifically so the ~20 components already consuming `useData()` needed minimal changes. What changed underneath:
- On mount, it now fetches for real: all courses, then (in parallel) each course's classes, then (in parallel) each class's assessments — populating the exact same shapes the mock data used to, just with real UUIDs as the keys instead of fabricated slugs. A `loading`/`error` pair was added to the context so pages can show a real loading state instead of a fake timer.
- Every CRUD action now calls the real API and merges the real response back into local state, instead of fabricating an object client-side. `addClass` in particular became a two-step sequence: create the class, then — if a Course Policy PDF was provided — upload it. This *restored real functionality that already existed in the UI but was being silently thrown away*: the "Add Class" form has always required a Course Policy PDF and validated its presence, but the mock implementation just discarded the `File` object after validation and never did anything with it.

### 3.5 Wiring the forms and fixing what surfaced along the way

Every modal (`CourseModal`, `AddClassModal`, `AddAssessmentModal`, `EditAssessmentModal`) had its fake `await new Promise(r => setTimeout(r, 600))` replaced with the real API call, reusing each modal's existing `submitting`/`error` state — so the same loading spinners and disabled-button behavior that were already built just now reflect a real request instead of a fixed timer, and real backend errors (like a duplicate course code) now actually show up where the UI already had a place to show them.

Two real, independent bugs were found and fixed as a side effect of this work, not because they were being specifically hunted for:
- **The Delete Assessment button did nothing.** `AssessmentGrid.tsx` received an `onDelete` callback from its parent page but never passed it down to `DeleteAssessmentModal` — the confirm button only ever closed the dialog. This had nothing to do with the backend being missing; it would have been broken even against a real API. Fixed by threading the prop through and pointing it at the real delete call.
- **`EditAssessmentModal` silently dropped the date and description fields** typed into the form — collected via `FormData`, never included in the object sent to `onEdit`/`onAdd`. With a real `date` field now existing on the backend, this is fixed (`description` still has nowhere to go — no such column exists — documented rather than silently dropped, see FE-side notes below).

The shared `DeleteConfirmationModal` (used by Course, Class, and now Assessment delete) previously called `onConfirm()` and closed itself in the same synchronous tick, with no way to know if the delete had actually succeeded. It now supports an async `onConfirm`, shows its own loading spinner while the request is in flight, and — critically — surfaces a real error message (e.g. the backend's 409 "this class still has students/course policies/assessments, remove those first") instead of closing and pretending success regardless.

### 3.6 The assessment workspace — replacing the fake "Generate Attainment" flow with the real pipeline

This was the core of the integration. The real sequence, using entirely pre-existing backend endpoints:

1. **Resolve which Course Policy to validate the Question Paper against.** The workspace has no picker for this, so the most recently uploaded Course Policy for the class is used automatically (the list endpoint already returns most-recent-first — no new backend call needed for this).
2. **Upload the Question Paper**, which triggers the real AI extraction: the actual questions in the PDF get persisted, each auto-tagged with the CO(s) it maps to, validated against that Course Policy's real COs.
3. **Upload the Marks workbook**, which persists real Student rows and their per-question marks.
4. **Run the attainment calculation** against what was just persisted, getting back real per-question and per-CO attainment percentages.

Real `processing`/`completed`/error states replace the fake ones, reusing the exact same status UI (spinner, toast, disabled-button-once-complete) that already existed — none of that was rebuilt, just repointed at real async work with a real error path added for the first time (previously there was no failure mode to handle at all, since nothing could actually fail).

The **Download Report** button, which previously had no `onClick` handler whatsoever, now generates the report against the real calculation and downloads the actual `.xlsx` file as a blob (necessary specifically because the download needs to carry the optional API-key header, which a plain link can't do).

The **Statistics/Tables/Charts** sections on the workspace page — previously 100% hardcoded fake numbers, completely disconnected from whatever assessment you were actually looking at — now render real data: real CO attainment percentages, real per-question breakdowns, real student counts, with question numbers and CO codes resolved from the real persisted data rather than the previous fixed `[1,2,3,4,5]` placeholder loops.

Two things were deliberately **not** invented, on purpose, in this step:
- The backend returns per-CO attainment percentages but no single blended "overall attainment %" figure — nothing anywhere specifies what that should be. A simple average of the per-CO percentages was used as a documented, clearly-flagged assumption (see `services/attainment.ts`'s `overallAttainmentPercentage()`), not silently baked in.
- No "average marks per question" data exists anywhere on the backend (no field for it, no endpoint that returns raw per-student marks). Rather than fabricating a number, that table column renders `—`, and the gap is written up as a backend item (BE-002) instead.

For Quiz-type assessments specifically, the existing "Map Questions" modal (a fixed grid of 12 hardcoded question slots against 6 hardcoded COs) was left completely untouched — its data was never sent anywhere before this work and still isn't, and the real Generate button behind it now does the genuine backend workflow regardless. This modal is now genuinely redundant (the real QP upload auto-extracts the actual mapping from the actual PDF), but removing or redesigning it would have been changing existing UX/business logic beyond "wire the button to real data" — that mismatch is written up (FE-005) as something needing a product decision, not resolved unilaterally.

### 3.7 Routing changes

With the "use the real UUID as the URL segment" decision from 3.2, most of the page-level lookup code needed **no changes at all** — `courses.find(c => c.course_slug === courseSlug)` already worked correctly once `course_slug` started holding a real UUID; only the *value* flowing into the URL changed, not the lookup logic. `AssessmentCard`'s link was the one place that needed an actual code change, since it was computing its href from the assessment's *name* rather than an id — switched to use the real `assessment.id` directly, which also happens to be what fixes the rename-breaks-the-URL bug mentioned above.

### 3.8 Verification performed

- `tsc --noEmit` across the whole frontend: zero errors, run twice (once mid-work, once as a final pass after clearing a stale `.next` build-cache artifact that was producing one unrelated phantom error).
- `eslint` run both across the whole repo and scoped specifically to every file touched: zero *new* warnings or errors introduced by this work. (A handful of pre-existing `react-hooks/set-state-in-effect` errors exist elsewhere in the repo, in files either untouched or where only unrelated lines were edited — confirmed pre-existing by checking against the original file contents read at the start of the session, not something this work caused.)
- A full `next build` (production build): compiled successfully, passed type-checking, and statically generated every route — meaningful because it proves the whole app assembles correctly end-to-end, even though it can't prove the *runtime* behavior against a live backend (see limitation below).
- **What could not be verified**: this sandbox has no network path to the real Supabase Postgres instance or a local Ollama server (confirmed early in Session 1 — a DNS resolution to Supabase failed outright). No live click-through, no real database write, no real AI extraction was possible from here. A local `npm run dev` + `uvicorn` pass against the real stack is recommended as the next step to confirm live behavior.

---

## Part 4 — Everything still open, and why it wasn't just built

Two files hold the detailed, implementation-ready specs for these — this is a summary of what's in them and why each one was left as a documented gap instead of guessed at.

**`docs/backend code needed.md`:**
- **BE-001** — no teacher/user/auth model at all. Blocks real profile persistence, avatar upload, and sign-out (all currently local-only UI stubs). Also raises an unanswered question the codebase gives no signal on either way: is this app meant to be single-tenant (one shared view) or per-teacher-scoped? That answer changes the whole shape of the fix, so it wasn't guessed.
- **BE-002** — no "average marks" data anywhere (not on the calculation schema, and no endpoint exposes raw per-student marks even though they're persisted).
- **BE-003** — no class-level or dashboard-level CO/PO rollup across multiple assessments. The class-dashboard's CO/PO charts are left on their original hardcoded data rather than have an aggregation rule invented for them.
- **BE-004** — no dashboard summary endpoint; the frontend does N+1 fetches instead (fine at today's scale, flagged as a future optimization).
- **BE-005** — what "attainment" should even mean for assessment types with no Question Paper (Project, Research, etc.) is genuinely undefined; the real pipeline is wired up regardless and will surface the backend's own honest validation error rather than fake a result.
- **BE-006** — the Help tab's FAQ/Contact/Report buttons have no backend and it's unclear if they're meant to.

**`docs/frontend code needed.md`:**
- **FE-001** — no UI to browse a class's student roster (the backend endpoint exists, unused).
- **FE-002** — no UI to view a Course Policy's persisted CO/PO/PSO/mapping detail after upload (it's extracted and saved now, but never shown back to the user).
- **FE-003** — no UI to browse/delete past marks uploads.
- **FE-004** — no UI to see attainment/report history; a completed calculation only lives in the page's local state and is lost on refresh even though it's safely in the database.
- **FE-005** — the Quiz "Map Questions" modal mismatch described in 3.6, needing a product decision (remove it, repurpose it as a review UI over the real extraction, or keep it for an unstated reason).

None of these were built speculatively — the instruction going in was to document genuine gaps rather than invent UI or business logic nobody asked for, and that's what these represent.
