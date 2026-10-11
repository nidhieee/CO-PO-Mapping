# Setup and Architecture

## 1. Purpose

This document covers everything needed to run AttainX locally, the overall system architecture, the backend service structure, and the frontend application structure as they exist today.

## 2. How it works now

### 2.1 Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16.2 (App Router), React 19, Tailwind CSS v4 |
| Backend | Python / FastAPI, Uvicorn |
| ORM | SQLAlchemy; migrations via Alembic |
| Database | PostgreSQL on Supabase (session pooler connection via `psycopg` driver) |
| AI | Ollama running `qwen2.5:7b` locally at `http://127.0.0.1:11434` |
| Frontend state | React Context (`DataProvider.tsx`); the `mock/` folder is gone — all data comes from the real API |

### 2.2 Current system diagram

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

### 2.3 Backend folder structure

```
backend/
├── alembic/              – Database migration scripts
├── models/               – SQLAlchemy ORM models (courses, classes, students, assessments, CP, marks, attainment, reports, documents)
├── modules/              – Domain-specific AI/processing logic
│   ├── cp/               – Course Policy extraction (llm_client.py, cp_parser_ai.py, cp_extractor.py, cp_validator.py)
│   ├── qp/               – Question Paper extraction (llm_client.py, qp_parser_ai.py)
│   ├── marks/            – Excel marks parsing (marks_extractor.py, marks_parser.py, marks_normalizer.py, marks_validator.py)
│   ├── attainment/       – Pure attainment calculation functions (attainment_service.py)
│   └── report/           – Excel report generation (report_generator.py)
├── routes/               – API endpoint definitions grouped by resource (courses, classes, course_policies, assessments, questions, students, marks, attainment, reports)
├── schemas/              – Pydantic validation schemas
├── services/             – Business logic and database operations (one file per domain)
├── shared/               – Shared utilities (pdf_utils.py, file_utils.py — note: excel_utils.py and text_normalizer.py are unused, see B-28)
├── output/               – Generated reports directory (local disk only; reports/Attainment_Report.xlsx committed — see T0.11)
├── main.py               – Application entry point; also contains the legacy /extract, /attainment, /attainment/report routes
├── config.py             – Environment configuration (.env loader)
├── database.py           – DB connection setup (raises clear RuntimeError if DATABASE_URL is missing)
└── requirements.txt      – Python dependencies (unpinned; `requests` missing — see B-23)
```

**Service layer pattern:** every route imports only from `services/`; services call `modules/` for heavy work; no raw ORM in routes. Service errors are typed (`NotFoundError`, `ConflictError`, `OwnershipMismatchError`, `PayloadTooLargeError`, etc. — see `services/errors.py`). Central exception handlers in `main.py` convert `ServiceError`, `HTTPException`, and Pydantic `RequestValidationError` into a unified `{"error": {"type": ..., "message": ..., "field": ...}}` response shape. An inner HTTP middleware behind `CORSMiddleware` catches unexpected server exceptions and returns a 500 JSON response with full CORS headers (fixing B-18). Routes re-raise domain/HTTP errors before generic extraction catch-alls, returning a sanitized 502 with no raw exception text (fixing B-17, S-06).

**Two parallel pipelines (legacy vs. real):** `main.py` contains legacy stateless routes (`POST /extract`, `POST /attainment`, `GET /attainment/report`) that run the whole CP+QP+Marks pipeline in one request, save nothing to the database, and overwrite a single shared file. These predate the persistence layer and have no auth. The real API is `/api/v1/*`. See B-28 and T0.9.

### 2.4 Backend API endpoints (real `/api/v1/*`)

| Group | Endpoints |
|---|---|
| Health | `GET /health/db` |
| Courses | `GET`, `POST /api/v1/courses`; `GET`, `PATCH`, `DELETE /api/v1/courses/{id}` |
| Classes | `GET`, `POST /api/v1/classes`; `GET`, `PATCH`, `DELETE /api/v1/classes/{id}`; `GET /api/v1/classes/{id}/students`; `GET /api/v1/classes/{id}/course-policies` |
| Course Policies | `POST /api/v1/course-policies` (upload); `GET /api/v1/course-policies/{id}` |
| Assessments | `GET`, `POST /api/v1/assessments`; `GET`, `PATCH`, `DELETE /api/v1/assessments/{id}`; `GET /api/v1/assessments/{id}/attainment-calculations`; `GET /api/v1/assessments/{id}/marks-uploads` |
| Questions | `POST /api/v1/questions` (upload QP); `GET /api/v1/questions/{id}` |
| Marks | `POST /api/v1/marks-uploads` (upload); `DELETE /api/v1/marks-uploads/{id}` |
| Attainment | `POST /api/v1/attainment-calculations`; `GET /api/v1/attainment-calculations/{id}` |
| Reports | `POST /api/v1/reports`; `GET /api/v1/reports/{id}` |

No auth exists today (S-01). The optional `X-API-Key` header gate is set by the `API_KEY` env var; if unset it's a no-op. Key comparison is not constant-time (S-02, fixed in T0.9).

### 2.5 Frontend folder structure

```
frontend/
├── app/                  – Next.js App Router pages and layouts
│   └── (teacher)/        – All teacher-facing routes
│       ├── dashboard/     – Main dashboard
│       ├── [courseSlug]/[classSlug]/            – Class detail page
│       └── [courseSlug]/[classSlug]/[assessmentSlug]/ – Assessment workspace page
├── components/           – Reusable UI components grouped by feature
│   ├── dashboard/        – StatsGrid, CourseGrid, SearchBar, EmptyState, AccountPanel
│   ├── class-dashboard/  – ChartsSection (currently hardcoded, see B-26), AddAssessmentModal, DeleteAssessmentModal
│   ├── assessment-workspace/ – Workspace page components (StatisticsSection, WorkspaceTablesSection, WorkspaceChartsSection, DownloadSection)
│   │   └── templates/    – Per-type workspace templates (QuizAssessmentTemplate with mock QuestionMappingModal — see §3d in PLAN.md)
│   └── providers/        – DataProvider.tsx (React Context, now calls real API)
├── hooks/                – Custom React hooks
├── lib/                  – Utility functions
├── services/             – API client layer
│   ├── apiClient.ts      – Shared fetch wrapper (GET/POST/PATCH/DELETE, multipart upload, blob download, ApiError parsing)
│   ├── courses.ts, classes.ts, coursePolicies.ts, assessments.ts, questions.ts, students.ts, marksUploads.ts, attainment.ts, reports.ts
├── types/                – TypeScript interface definitions
└── package.json          – Node dependencies
```

**Frontend routes use readable slugs, never ids (UX-04, DEC-34).** Dynamic routes: `/` → `/dashboard`; `/[courseSlug]` → course page; `/[courseSlug]/[classSlug]` → class detail; `/[courseSlug]/[classSlug]/[assessmentSlug]` → assessment workspace — e.g. `/dm/btech-aids-a/mt-1`.
- Each course, class and assessment has a `slug` from the backend (see database.md §2.3). In client state it is `course_slug` / `class_slug` / `slug`; the UUID stays in `id`.
- **Building URLs:** only through `frontend/lib/routes.ts` (`coursePath`, `classPath`, `assessmentPath`, `resumeDraftPath`). No link or router push is built from an id.
- **Resolving URLs:** pages call `useRouteRecords({ courseSlug, classSlug?, assessmentSlug? })` (`frontend/hooks/useRouteRecords.ts`). It finds the records in the data `DataProvider` already loaded; when a slug is not there it asks the backend's by-slug lookups — if the record exists the data is reloaded, otherwise the page shows the shared `NotFoundState`. Every API call the page makes afterwards uses the resolved record's `id`.
- **Renames:** changing an abbreviation (or an assessment's name) changes the slug. A page showing that record replaces its URL with the new slug (`router.replace`); links copied before the rename show "not found".
- A course slug can never be `dashboard` (or another top-level route): reserved words get a "-2" suffix.

**Modals (one structure, DEC-35):** every modal, dialog and wizard is built with `components/shared/Modal.tsx`: a header (title, optional subtitle, the shared close button, divider), a scrolling body (24px padding, 16px between fields) and a footer (divider; secondary button left of the primary). Sizes are `sm` (confirmations, 440px), `md` (forms and upload dialogs, 600px) and `lg` (the account panel, 960px); height is capped at 90vh and the backdrop is the same everywhere. Passing `onSubmit` makes body and footer one form. Fields use the shared `Input`, `CustomSelect`, `CustomDatePicker` and `DisplayNameChoice`; a dialog-level error is `ModalError`; destructive actions use `Button variant="danger"`; extraction dialogs share `ExtractionProgress` / `ExtractionFailure` (`components/shared/ExtractionStatus.tsx`). Titles follow "Add <thing>" / "Edit <thing>". The old native-`<dialog>` modal and `FormModal` are gone.

**Modal close button:** `components/shared/ModalCloseButton.tsx`, rendered by `Modal` in every header: a primary-red circle with a white × that looks the same on hover; only the × rotates 90° on hover/focus and back (300 ms ease-out), and not at all under `prefers-reduced-motion`.

**Icons:** `lucide-react` only. The single hand-drawn SVG is the app logo (`components/icons/index.tsx`).

**State management:** `DataProvider.tsx` keeps `courses`, `classes` and `assessments` as `Record<UUID, …>` maps. On mount it fetches all courses, then in parallel each course's classes, then in parallel each class's assessments (N+1 load; see T4.5 for the planned dashboard endpoint). CRUD actions call the real API and merge the response back into local state.

**Correction from old docs:** `environment-setup.md` said "The frontend currently has no `.env.local` configuration, as it is fully disconnected." This was true at the time of writing but is now outdated: `frontend/.env.local` and `.env.local.example` exist with `NEXT_PUBLIC_API_BASE_URL` and optional `NEXT_PUBLIC_API_KEY`.

**Correction from old docs:** `PROJECT_OVERVIEW.md` said "The `services/` folder exists but only contains a `README.md`." This was true when the project was all-mock; it now contains the full API client layer.

### 2.6 Environment variables

**Backend** (`backend/.env`):
- `DATABASE_URL` — Supabase PostgreSQL connection string (psycopg driver). Required; missing crashes at startup.
- `OLLAMA_MODELS` — Path to Ollama model weights directory. Optional; if unset, Ollama uses its default.
- `OLLAMA_NUM_CTX` — LLM context window size. Default: `16384`.
- `API_KEY` — Optional API key gate for `/api/v1/*`. If unset, no authentication is required.

**Frontend** (`frontend/.env.local`):
- `NEXT_PUBLIC_API_BASE_URL` — Backend base URL. Default: `http://127.0.0.1:8000`.
- `NEXT_PUBLIC_API_KEY` — Must match `API_KEY` if set on the backend. ⚠ This value is baked into browser JavaScript and is therefore public — see S-02.

### 2.7 Running locally (Windows)

**Prerequisites:** Python 3.11+ (pinned in `.python-version` once T0.1 is done), Node.js 18+, Ollama installed with `qwen2.5:7b` pulled, a Supabase project.

**Quick start (OPS-02, DEC-31):** run `npm run dev` from the repo root; run `npm run setup` once on a new machine. Ollama is optional to start the app; start it yourself (`ollama serve`) only when you need extraction.

- The repo root has a small private `package.json` whose only dependency is `tree-kill` (run `npm install` in the root once). `npm run setup` runs `python -m pip install -r backend/requirements.txt` and `npm install` in `frontend/`.
- `npm run dev` (`scripts/dev.mjs`) starts **only** the backend (`<PYTHON> -m uvicorn main:app --reload --port <BACKEND_PORT>` in `backend/`) and the frontend (`npm run dev` in `frontend/`). It has nothing to do with Ollama: it never checks for, starts or stops it.
- Before starting it checks: Python is available, `backend/.env` exists, `frontend/node_modules` exists, and both ports are free. Each failed check prints a one-line fix (for a busy port: the PID and `taskkill /PID <pid> /T /F`) and nothing is started.
- **Ollama is optional (T0.2a).** The backend starts with Ollama stopped and never launches it; nothing in the codebase spawns a process. `GET /health/llm` returns `{"status": "ok" | "unavailable", "model": <name>, "model_found": bool}` by calling Ollama's `/api/tags` with a 3 s timeout (`backend/services/llm_health.py`; always HTTP 200). The Course Policy and Question Paper uploads make the same check right before extracting: Ollama unreachable → 503 "AI service is not running. Start Ollama (ollama serve) and try again."; model missing → 503 "Model <name> not found in Ollama. Check OLLAMA_MODELS or run: ollama pull <name>." Nothing is extracted or saved in either case. The class wizard's step 2, "Replace course policy" and the Question Paper extract/replace show that message under "AI service unavailable" with a Retry button.
- Log lines are prefixed with a coloured `[backend]` / `[frontend]`. Once the backend answers on `/docs` (waits up to 60 s) both URLs are printed.
- Ctrl+C, closing the terminal, or either process exiting kills both process trees and prints what stopped. A second Ctrl+C forces exit.
- Optional machine-specific settings live in a gitignored root `.env.dev` (documented in `.env.dev.example`): `PYTHON` (default `python` on Windows, `python3` elsewhere), `BACKEND_PORT` (8000), `FRONTEND_PORT` (3000). A non-default `BACKEND_PORT` is passed to the frontend as `NEXT_PUBLIC_API_BASE_URL`; a non-default `FRONTEND_PORT` is blocked by the backend's CORS list (S-11).
- `frontend/next.config.ts` pins `turbopack.root` and `outputFileTracingRoot` to the `frontend/` folder, so the root `package.json` / lockfile cannot be mistaken for the workspace root (which causes the "React Client Manifest" error).

**Troubleshooting:**
- *Port busy:* run the `taskkill /PID <pid> /T /F` command that `npm run dev` prints; an earlier backend or frontend is usually still running.
- *"AI service is not running" when extracting:* start Ollama (`ollama serve`) and press Retry; `GET /health/llm` shows what the backend sees.
- *Ollama shows no models:* check `OLLAMA_MODELS`. It must point at the folder holding the models and be set for the terminal that runs `ollama serve`; pull the model (`ollama pull qwen2.5:7b`) only if it really is missing.
- *Frontend stuck* (blank page, endless compiling, "React Client Manifest" error): stop `npm run dev`, delete `frontend/.next`, start again.

The manual steps below are what the two scripts run.

**Backend:**
```powershell
cd backend
# Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate
# Install dependencies
python -m pip install -r requirements.txt
# Create backend/.env with your DATABASE_URL
# Run migrations
python -m alembic upgrade head
# Start the server
python -m uvicorn main:app --reload --port 8000
```

**Frontend:**
```powershell
cd frontend
npm install
# Create frontend/.env.local with NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
npm run dev
# Starts on http://localhost:3000
```

**Ollama:**
```powershell
ollama pull qwen2.5:7b
ollama serve
```

**Ports:** backend on 8000, frontend on 3000, Ollama on 11434.

⚠ Note: `backend/.env` is `.gitignore`d and was never committed (the `environment-setup.md` claim that credentials were committed was verified to be inaccurate by `git log --all`).

### 2.6 Running tests

Tests run with `pytest` from the repository root:
```powershell
python -m pytest backend/tests -q
```
- **Database isolation:** All tests use `DATABASE_URL` via the `db_session` fixture in `backend/tests/conftest.py`. Each test runs inside a connection with a nested savepoint (`join_transaction_mode="create_savepoint"`). When the test completes, the outer transaction is rolled back, guaranteeing zero residual rows in the database.
- **LLM isolation:** Tests do not require or call Ollama. There is no startup Ollama check any more (T0.2a); `conftest.py` makes the per-extraction availability check answer "ok", and `FakeLLMProvider` intercepts CP and QP calls to return recorded synthetic JSON responses from `backend/tests/fixtures/`.
- **Data factories:** Helper factories (`make_course`, `make_class`, `make_assessment`, `make_questions`) in `conftest.py` eliminate repetitive model boilerplate across tests.

### 2.7 Resetting data

To wipe all application data before a demo or clean test runs, execute:
```powershell
python backend/scripts/reset_data.py
```
- **Safety gates:** Displays the database host and current row count for every table in the public schema. Requires explicitly typing `"RESET"` to proceed; any other input safely aborts without changes.
- **Behavior:** Executes `TRUNCATE TABLE ... RESTART IDENTITY CASCADE` on all tables except `alembic_version` (preserving table schemas, columns, migrations, and constraints). Also removes all generated report files in `REPORTS_DIR`.

## 3. Known issues

- **B-16** — Upload routes block the event loop for minutes during LLM extraction. → [PLAN.md T0.2](PLAN.md)
- **B-19** — The API refuses to start unless Ollama is running. → fixed by [PLAN.md T0.2a](PLAN.md) (DONE 2026-10-12)
- **B-23** — `requests` is missing from requirements; no pinned versions; `.xls` needs `xlrd` not listed. → [PLAN.md T0.1](PLAN.md)
- **S-01** — No login or permission checks on any endpoint. → [PLAN.md T1.1](PLAN.md)
- **S-02** — API key is publicly visible in browser JavaScript. → [PLAN.md T0.9](PLAN.md)
- **S-03** — Legacy endpoints bypass the API key entirely. → [PLAN.md T0.9](PLAN.md)
- **S-11** — Security headers (CSP, HSTS) and production CORS origins not set. → [PLAN.md T5.4](PLAN.md)
- **OPS-01** — Dev and testing against Supabase: resolved by test transactional rollback (leaving zero rows) and manual reset script (DEC-26). → [PLAN.md H-4](PLAN.md)

## 4. Open questions

- [D-13](shared_decisions.md) — Local-only Ollama required, or may CP/QP text go to a hosted model?
- [D-16](shared_decisions.md) — OK to delete the legacy routes?

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Initial Next.js App Router scaffolding and static UI component creation. `config.py` and `.env` structure implemented. | environment-setup.md, frontend-architecture.md |
| 2026-09-05 | Documented critical API disconnection, finalized decision to migrate routing from slugs to UUIDs. Flagged security leak of committed `.env` file (subsequently verified as inaccurate). | frontend-architecture.md, environment-setup.md |
| 2026-09-09 | Added 20 MB upload size limit, optional API-key gate, CORS `allow_credentials=False`, `.env.example`. | manav_work.md |
| 2026-09-10 | Frontend fully wired to the real `/api/v1/*` API. `services/` directory built out with full API client layer. `frontend/.env.local` and `.env.local.example` added. | manav_work.md |
| 2026-09-30 | Architecture reviewed in full audit. Legacy vs. real pipeline documented. `.venv` confirmed empty; dependencies confirmed unpinned. | Audit of 2026-09-30 (§2, §3) |
| 2026-10-10 | Merge-conflict markers resolved in `qp/llm_client.py`, `EditAssessmentModal.tsx`, `AddClassModal.tsx`. | PLAN.md H-1 |
| 2026-10-11 | Standardized API error responses across `ServiceError`, `HTTPException`, and `ValidationError`; inner HTTP middleware ensures 500 responses retain CORS headers; CP/QP routes re-raise domain errors and sanitize 502 extraction errors (B-17, B-18, S-06). | PLAN.md T0.3 |
| 2026-10-11 | Pinned backend `requirements.txt` with `requests` added, pinned `requirements-dev.txt` (`pytest`, `httpx`), added `backend/.python-version` (3.13), created root `README.md` with Windows onboarding instructions, and rejected legacy `.xls` marks uploads with HTTP 400 (.xlsx only, DEC-23). Fixes B-23. | PLAN.md T0.1, DEC-23 |
| 2026-10-11 | Legacy routes `/extract`, `/attainment`, `/attainment/report` disabled by default behind `ENABLE_LEGACY_ROUTES` (404); constant-time API key check using `hmac.compare_digest`; documented that `NEXT_PUBLIC_*` is public (fixes S-02, S-03; decides D-16 via DEC-24). | PLAN.md T0.9, DEC-24 |
| 2026-10-11 | Built automated test harness and CI workflow: connection-level transactional test rollback leaving zero rows, FakeLLMProvider returning synthetic CP/QP fixtures without Ollama, data factories, reset_data.py TRUNCATE utility with confirmation and report purge, and GitHub Actions CI workflow (T0.10, DEC-26). | PLAN.md T0.10 |
| 2026-10-11 | Repo hygiene and CI enforcement: untracked generated files (`backend/output/Attainment_Report.xlsx`, `frontend/tsconfig.tsbuildinfo`), purged dead code (`excel_utils`, `text_normalizer`, `_resolve_question_hierarchy`), added module logging replacing prints, resolved 4 ESLint errors, and removed `continue-on-error` from CI workflow (T0.11, fixes B-28). | PLAN.md T0.11, B-28 |
| 2026-10-11 | OPS-02: one-command dev startup. Root `package.json` with `npm run dev` / `npm run setup` (`scripts/dev.mjs`, `scripts/setup.mjs`), optional root `.env.dev`, preflight checks, prefixed logs, both process trees killed on exit; Ollama is started separately (DEC-31). `next.config.ts` pins Turbopack's root to `frontend/`. Added Quick start and Troubleshooting. | PLAN.md OPS-02 |
| 2026-10-12 | UX-04 (DEC-34): URLs use readable slugs (`/dm/btech-aids-a/mt-1`) built by `lib/routes.ts` and resolved by `useRouteRecords` plus the backend's by-slug lookups; ids no longer appear in the address bar. `ModalCloseButton` restyled (static background, rotating ×) and shown by the shared `Modal` even without a title. | PLAN.md UX-04 |
| 2026-10-12 | T0.2a (fixes B-19): Ollama is optional. Startup Ollama check and `ollama serve` launch removed from `main.py`; `GET /health/llm` added; CP/QP uploads answer 503 with a clear message when Ollama is down or the model is missing; `npm run dev` no longer checks for Ollama; the UI shows the message with a Retry button. | PLAN.md T0.2a |
| 2026-10-12 | Modal close button restyled: primary-red circle with a white ×, unchanged on hover; the × alone rotates 90° on hover/focus via CSS (`.modal-close-button` in `globals.css`, 250 ms, transform only), not at all under `prefers-reduced-motion`. `<html>` gained `data-scroll-behavior="smooth"` to silence Next.js's scroll-behavior warning. | UX-04 follow-up |
| 2026-10-12 | UI consistency pass (DEC-35): one shared `Modal` structure for every modal, dialog and wizard (header / scrolling body / footer, sm-md-lg widths, 90vh cap, one backdrop), `FormModal` and the native-dialog modal removed, "Add / Edit <thing>" titles, shared `ModalError`, `ExtractionProgress` / `ExtractionFailure` and a `danger` button variant; custom inline-SVG icons replaced with `lucide-react` (only the logo SVG remains); close button rotation tuned (300 ms ease-out). | DEC-35 |
