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
| Sign-in | Supabase Auth (email + password); the backend verifies the access token with PyJWT (§2.8) |
| AI | Ollama running `qwen2.5:7b` locally at `http://127.0.0.1:11434` |
| Frontend state | React Context (`DataProvider.tsx`); the `mock/` folder is gone — all data comes from the real API |

### 2.2 Current system diagram

```
Next.js 16 / React 19 (client components)       FastAPI (one process)                        External
┌────────────────────────────────┐   fetch   ┌───────────────────────────────────────┐
│ DataProvider: courses→classes→ │ ────────▶ │ /api/v1/* routers (signed-in users)    │
│   assessments (eager N+1 load) │           │   └ services/*  (persistence)          │──▶ Postgres (Supabase)
│ CP / QP upload = 202 + job id, │           │       ├ job_service: save the PDF to   │      ▲  jobs table
│   then useJob polls            │           │       │   tmp_jobs/, queue a job (202) │      │
│   GET /jobs/{id} every 2 s     │           │       ├ modules/marks   (pandas)      │      │
│ Marks upload → "Generate" =     │           │       ├ modules/attainment (pure fns) │      │
│   calculation                   │           │       └ modules/report  (openpyxl) ───│──▶ local disk output/reports
│ "Download" = new report/click   │           │ Legacy (off by default): /extract,      │      │
└────────────────────────────────┘           │   /attainment, /attainment/report      │      │
                                              └───────────────────────────────────────┘      │
                                              Worker: python -m worker (one process)          │
                                              ┌───────────────────────────────────────┐      │
                                              │ claims the oldest queued job           │──────┘
                                              │   └ modules/cp, qp  (LLM) ────────────│──▶ Ollama qwen2.5:7b @127.0.0.1
                                              │ one job at a time; saves via services/ │
                                              └───────────────────────────────────────┘
```

### 2.3 Backend folder structure

```
backend/
├── alembic/              – Database migration scripts
├── auth/                 – Sign-in (T1.1): tokens.py verifies Supabase access tokens, dependencies.py is the `current_user` dependency
├── models/               – SQLAlchemy ORM models (courses, classes, students, assessments, CP, marks, attainment, reports, documents, jobs, audit_log)
├── modules/              – Domain-specific AI/processing logic
│   ├── cp/               – Course Policy extraction (llm_client.py, cp_parser_ai.py, cp_extractor.py, cp_validator.py)
│   ├── qp/               – Question Paper extraction (llm_client.py, qp_parser_ai.py)
│   ├── marks/            – Excel marks parsing (marks_extractor.py, marks_parser.py, marks_normalizer.py, marks_validator.py)
│   ├── attainment/       – Pure attainment calculation functions (attainment_service.py)
│   └── report/           – Excel report generation (report_generator.py)
├── routes/               – API endpoint definitions grouped by resource (courses, classes, course_policies, assessments, questions, students, marks, attainment, reports, jobs, audit)
├── schemas/              – Pydantic validation schemas
├── services/             – Business logic and database operations (one file per domain)
├── shared/               – Shared utilities (pdf_utils.py, file_utils.py — note: excel_utils.py and text_normalizer.py are unused, see B-28)
├── worker/               – Background extraction worker (T1.3): `python -m worker`; runner.py holds the loop
├── tmp_jobs/             – Uploaded PDFs waiting for the worker (`JOB_TMP_DIR` default; gitignored; each file is deleted when its job finishes)
├── output/               – Generated reports directory (local disk only; reports/Attainment_Report.xlsx committed — see T0.11)
├── main.py               – Application entry point; also contains the legacy /extract, /attainment, /attainment/report routes
├── config.py             – Environment configuration (loads the single root `.env` with python-dotenv)
├── database.py           – DB connection setup (raises clear RuntimeError if DATABASE_URL is missing)
└── requirements.txt      – Python dependencies (unpinned; `requests` missing — see B-23)
```

**Service layer pattern:** every route imports only from `services/`; services call `modules/` for heavy work; no raw ORM in routes. Service errors are typed (`NotFoundError`, `ConflictError`, `OwnershipMismatchError`, `PayloadTooLargeError`, etc. — see `services/errors.py`). Central exception handlers in `main.py` convert `ServiceError`, `HTTPException`, and Pydantic `RequestValidationError` into a unified `{"error": {"type": ..., "message": ..., "field": ...}}` response shape. A `ServiceError` may carry structured `details` (T2.1), sent as `error.details` — e.g. the blocking validation errors of a refused verify, or the uses of a CO that cannot be deleted. `InvalidInputError` (a well-formed request that refers to something it may not use) maps to 422. An inner HTTP middleware behind `CORSMiddleware` catches unexpected server exceptions and returns a 500 JSON response with full CORS headers (fixing B-18). Routes re-raise domain/HTTP errors before generic extraction catch-alls, returning a sanitized 502 with no raw exception text (fixing B-17, S-06).

**Two parallel pipelines (legacy vs. real):** `main.py` contains legacy stateless routes (`POST /extract`, `POST /attainment`, `GET /attainment/report`) that run the whole CP+QP+Marks pipeline in one request, save nothing to the database, and overwrite a single shared file. These predate the persistence layer and have no auth. The real API is `/api/v1/*`. See B-28 and T0.9.

### 2.4 Backend API endpoints (real `/api/v1/*`)

| Group | Endpoints |
|---|---|
| Health (public) | `GET /health/db`, `GET /health/llm` |
| Account | `GET /api/v1/me`; `POST /api/v1/me/password-changed` |
| Courses | `GET`, `POST /api/v1/courses`; `GET`, `PATCH`, `DELETE /api/v1/courses/{id}` |
| Classes | `GET`, `POST /api/v1/classes`; `GET`, `PATCH`, `DELETE /api/v1/classes/{id}`; `GET /api/v1/classes/{id}/students`; `GET /api/v1/classes/{id}/course-policies` |
| Course Policies | `POST /api/v1/classes/{id}/course-policy` (upload: queues a job, answers `202 {job_id}`); `GET /api/v1/course-policies/{id}` |
| Assessments | `GET`, `POST /api/v1/assessments`; `GET`, `PATCH`, `DELETE /api/v1/assessments/{id}`; `GET /api/v1/assessments/{id}/attainment-calculations`; `GET /api/v1/assessments/{id}/marks-uploads` |
| Questions | `POST /api/v1/assessments/{id}/questions` (upload QP: queues a job, answers `202 {job_id}`); `GET /api/v1/assessments/{id}/questions` |
| Jobs | `GET /api/v1/jobs/{id}`; `POST /api/v1/jobs/{id}/dismiss`; `GET /api/v1/classes/{id}/jobs/active`; `GET /api/v1/assessments/{id}/jobs/active` |
| Audit | `GET /api/v1/classes/{id}/audit`; `GET /api/v1/assessments/{id}/audit`; `GET /api/v1/audit` (admin) |
| Admin (ADMIN only) | `GET`, `POST /api/v1/admin/users`; `PATCH`, `DELETE /api/v1/admin/users/{id}`; `POST /api/v1/admin/users/{id}/deactivate`, `/reactivate`, `/reset-password`; `GET /api/v1/admin/courses`; `POST /api/v1/admin/courses/{id}/transfer` |
| Marks | `GET /api/v1/assessments/{id}/marks-template.xlsx` (the AttainX marks template, T3.2); `POST /api/v1/assessments/{id}/marks-uploads?dry_run=true\|false[&replace=true]` (only that template; dry run = preview, 200; save = 201); `DELETE /api/v1/marks-uploads/{id}`; `GET …/marks`, `…/marks/validate`, `POST …/marks/approve`, `…/marks/unlock` |
| Attainment | `POST /api/v1/attainment-calculations`; `GET /api/v1/attainment-calculations/{id}` |
| Reports | `POST /api/v1/reports`; `GET /api/v1/reports/{id}` |

Every `/api/v1/*` route needs a signed-in user: a Supabase access token in `Authorization: Bearer <token>`, else 401. What the user may see is decided by ownership (§2.8). Only the two health checks are public. The old `X-API-Key` gate is gone (T1.1).

### 2.5 Frontend folder structure

```
frontend/
├── app/                  – Next.js App Router pages and layouts
│   ├── login/            – Sign-in page (email + password)
│   └── (teacher)/        – All teacher-facing routes; its layout is guarded by AuthProvider
│       ├── dashboard/     – Main dashboard
│       ├── [courseSlug]/[classSlug]/            – Class detail page
│       ├── [courseSlug]/[classSlug]/course-policy/ – Course Policy review page (T2.2)
│       └── [courseSlug]/[classSlug]/[assessmentSlug]/ – Assessment workspace page
├── components/           – Reusable UI components grouped by feature
│   ├── dashboard/        – StatsGrid, CourseGrid, SearchBar, EmptyState, Navbar
│   ├── class-dashboard/  – ChartsSection (currently hardcoded, see B-26), AddAssessmentModal, DeleteAssessmentModal
│   ├── review/           – review parts: Course Policy page (EditableTable, MappingGrid, CoursePolicyDetailsForm, T2.2), question paper modal (QuestionPaperReviewModal, QuestionTable, QuestionGroupsStep, questionPaper.ts, T2.3), shared ValidationPanel, ReviewSteps, ReviewConfirmModals
│   ├── assessment-workspace/ – Workspace page components (StatisticsSection, WorkspaceTablesSection, WorkspaceChartsSection, DownloadSection)
│   │   └── templates/    – Per-type workspace templates (Midterm, Quiz, MarksOnly; the mock QuestionMappingModal was removed in T0.7)
│   └── providers/        – AuthProvider.tsx (route guard + the signed-in user), DataProvider.tsx (that user's courses, classes, assessments)
├── hooks/                – Custom React hooks
├── lib/                  – Utility functions; supabase.ts (the Supabase client, sign-in only)
├── services/             – API client layer
│   ├── apiClient.ts      – Shared fetch wrapper (GET/POST/PATCH/PUT/DELETE, multipart upload, `apiDownload` for files, ApiError parsing with `details` = the response's `error.details`); sends the access token, handles 401. **Every API call and download goes through it** (the base URL `NEXT_PUBLIC_API_BASE_URL` + the token) — never a raw `fetch` or a relative `/api/…` URL, which would reach the Next.js server (NEW-25)
│   ├── session.ts, me.ts – Access token / refresh / sign-out; `GET /api/v1/me`
│   ├── courses.ts, classes.ts, coursePolicies.ts, assessments.ts, questions.ts, students.ts, marksUploads.ts, attainment.ts, reports.ts
├── types/                – TypeScript interface definitions
└── package.json          – Node dependencies
```

**Frontend routes use readable slugs, never ids (UX-04, DEC-34).** Dynamic routes: `/` → `/dashboard`; `/[courseSlug]` → course page; `/[courseSlug]/[classSlug]` → class detail; `/[courseSlug]/[classSlug]/[assessmentSlug]` → assessment workspace — e.g. `/dm/btech-aids-a/mt-1`.
- Each course, class and assessment has a `slug` from the backend (see database.md §2.3). In client state it is `course_slug` / `class_slug` / `slug`; the UUID stays in `id`.
- **Building URLs:** only through `frontend/lib/routes.ts` (`coursePath`, `classPath`, `assessmentPath`, `coursePolicyReviewPath`, `resumeDraftPath`). No link or router push is built from an id.
- **Resolving URLs:** pages call `useRouteRecords({ courseSlug, classSlug?, assessmentSlug? }, { subPath? })` (`frontend/hooks/useRouteRecords.ts`). When the record is renamed while the page is open (its slug changed), the URL is replaced with the new slug plus `subPath` — the course policy review page passes `"/course-policy"` so it stays on itself (T2.2b). It finds the records in the data `DataProvider` already loaded; when a slug is not there it asks the backend's by-slug lookups — if the record exists the data is reloaded, otherwise the page shows the shared `NotFoundState`. Every API call the page makes afterwards uses the resolved record's `id`.
- **Renames:** changing an abbreviation (or an assessment's name) changes the slug. A page showing that record replaces its URL with the new slug (`router.replace`); links copied before the rename show "not found".
- A course slug can never be `dashboard` (or another top-level route), and an assessment slug can never be `course-policy` (the class's review page, T2.2): reserved words get a "-2" suffix (`models/slugs.py`).

**Modals (one structure, DEC-35):** every modal, dialog and wizard is built with `components/shared/Modal.tsx`: a header (title, optional subtitle, the shared close button, divider), a scrolling body (24px padding, 16px between fields) and a footer (divider; secondary button left of the primary). Sizes are `sm` (confirmations, 440px), `md` (forms and upload dialogs, 600px) and `lg` (multi-pane panels, 960px); height is capped at 90vh and the backdrop is the same everywhere. Passing `onSubmit` makes body and footer one form. Fields use the shared `Input`, `CustomSelect`, `CustomDatePicker` and `DisplayNameChoice`; a dialog-level error is `ModalError`; destructive actions use `Button variant="danger"`; extraction dialogs share `ExtractionProgress` / `ExtractionFailure` (`components/shared/ExtractionStatus.tsx`). Titles follow "Add <thing>" / "Edit <thing>". The old native-`<dialog>` modal and `FormModal` are gone.

**Modal close button:** `components/shared/ModalCloseButton.tsx`, rendered by `Modal` in every header: a primary-red circle with a white × that looks the same on hover; only the × rotates 90° on hover/focus and back, and not at all under `prefers-reduced-motion`. Since UX-05 the hover is CSS only (`.modal-close-button` / `.modal-close-icon` in `app/globals.css`; no React state): the icon has `transition: transform 200ms ease-out` (300 ms until T2.2b) and `will-change: transform` — `transform` is the only transitioned property and the circle itself has no transition, so hovering never repaints its background.

**Colours (DEC-39, DEC-50, DEC-51):** tokens in `app/globals.css`. Brand red `--color-primary` is `#B22222`; its darker / lighter gradient ends (navbar, footer, login) and the mapping-grid shades `--color-strength-1/2/3` are `color-mix` of it. Stats / info cards (`.bg-card-dark-gradient`) run at 135deg from `--color-card-dark-deep` (the base mixed with 40% black) at the top-left to the base `--color-card-dark` `#334155` at the bottom-right. No component holds a hex red.

**Icons:** `lucide-react` only. The single hand-drawn SVG is the app logo (`components/icons/index.tsx`).

**State management:** `DataProvider.tsx` keeps `courses`, `classes` and `assessments` as `Record<UUID, …>` maps. On mount it fetches all courses, then in parallel each course's classes, then in parallel each class's assessments (N+1 load; see T4.5 for the planned dashboard endpoint). CRUD actions call the real API and merge the response back into local state. `refreshCourse(courseId, classId?)` loads one course again (courses and totals, that course's classes, the class's assessments) after a change made elsewhere — the course policy review page calls it after every save, since a CP edit can rename the course (T2.2b, DEC-54).

**Correction from old docs:** `environment-setup.md` said "The frontend currently has no `.env.local` configuration, as it is fully disconnected." This was true at the time of writing but is now outdated: `frontend/.env.local` and `.env.local.example` existed with `NEXT_PUBLIC_API_BASE_URL`; since 2026-10-12 the frontend's settings live in the single root `.env` (§2.6).

**Correction from old docs:** `PROJECT_OVERVIEW.md` said "The `services/` folder exists but only contains a `README.md`." This was true when the project was all-mock; it now contains the full API client layer.

### 2.6 Environment variables

**One file (DEC-38).** All configuration for the backend, the frontend and the dev scripts lives in one `.env` in the repository root. It is gitignored. `.env.example` in the root is the only committed template: it lists every variable with a comment and a placeholder. `npm run setup` creates `.env` from it if `.env` does not exist. There is no `backend/.env`, `frontend/.env.local` or `.env.dev` any more.

A real environment variable (set in the OS, CI or a deployment platform) always wins over the file.

**Who reads it:**
- **Backend** — `backend/config.py` loads it with python-dotenv, using an explicit path to the repo root. `alembic/env.py`, `scripts/seed_users.py`, `scripts/reset_data.py` and `tests/conftest.py` call the same loader.
- **Frontend** — `frontend/next.config.ts` loads it with `@next/env`'s `loadEnvConfig(<repo root>)`. Only `NEXT_PUBLIC_*` variables reach the browser. The config also removes every other variable the file added from the Next.js process, so frontend code cannot use a backend secret by accident.
- **Dev scripts** — `scripts/env.mjs` reads `PYTHON`, `BACKEND_PORT` and `FRONTEND_PORT` from it.

| Group | Variable | What it is |
|---|---|---|
| Database | `DATABASE_URL` | Supabase PostgreSQL connection string (psycopg driver). Required; the backend does not start without it. Secret. |
| Database | `DB_CONNECT_TIMEOUT_SECONDS` | Seconds to wait for a database connection. Default `5`. With `pool_pre_ping` and a 10 s pool timeout (`database.ENGINE_OPTIONS`), an unreachable database answers 503 "Database unavailable, please try again" instead of hanging. |
| Marks template | `TEMPLATE_SIGNING_KEY` | HMAC key that signs the marks templates (T3.2), so an upload can be checked to be the template AttainX made for that assessment. Secret, backend only. `npm run setup` generates one into `.env` when it is empty; changing it makes every template downloaded earlier unusable. Missing → template download / upload answer 503 naming the setting. |
| Supabase, backend-only | `SUPABASE_URL` | The Supabase project URL. Required: access tokens are checked against this project's signing keys and issuer. Without it every `/api/v1` request is 401. |
| Supabase, backend-only | `SUPABASE_JWT_SECRET` | Optional. Only for projects that still sign tokens with the legacy shared secret (HS256). Secret. |
| Supabase, backend-only | `SUPABASE_SERVICE_ROLE_KEY` | Used by the backend's admin panel (`auth/admin_client.py`: create, ban, delete users, set passwords) and by `scripts/seed_users.py`. Secret: it bypasses every access rule. It never gets a `NEXT_PUBLIC_` name, is never sent to the browser and is never logged. Without it the app runs, but the admin panel's user actions answer 502. |
| Supabase, public | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` | The project URL and its public anon key, for sign-in. Built into browser JavaScript; public by design. ⚠ Never give a secret a `NEXT_PUBLIC_` name. |
| Frontend | `NEXT_PUBLIC_API_BASE_URL` | Backend base URL as the browser reaches it. Default `http://127.0.0.1:8000`. |
| Ollama | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Where Ollama listens and the extraction model. They take effect only after T0.11b; until then the backend uses `http://127.0.0.1:11434` and `qwen2.5:7b`. |
| Ollama | `OLLAMA_NUM_CTX` | LLM context window size. Default `16384`. |
| Dev script | `BACKEND_PORT`, `FRONTEND_PORT`, `PYTHON` | Ports (8000, 3000) and the Python executable (`python` on Windows, `python3` elsewhere) used by `npm run dev` / `npm run setup`. |
| Seed | `DEV_SEED_PASSWORD` | The one password of the five seeded test accounts (min. 8 characters). Dev only. Secret. |
| Seed | `ENV` | Set to `production` on a real deployment; the seed script then refuses to run. |
| Reports | `REPORTS_DIR` | Folder for generated report workbooks. Default `backend/output/reports`. |
| Background jobs | `JOB_TMP_DIR` | Folder uploaded CP / QP files wait in until the worker has extracted them. Default `backend/tmp_jobs`. The backend and the worker must see the same folder. |
| Legacy flag | `ENABLE_LEGACY_ROUTES` | `true` switches on `/extract`, `/attainment`, `/attainment/report`. Default off. |

`OLLAMA_MODELS` (the folder Ollama keeps its models in) is **not** in `.env`: it belongs to Ollama itself. Set it in Windows with `setx OLLAMA_MODELS "D:\ollama\models"` and restart Ollama.

### 2.7 Running locally (Windows)

**Prerequisites:** Python 3.11+ (pinned in `.python-version` once T0.1 is done), Node.js 18+, Ollama installed with `qwen2.5:7b` pulled, a Supabase project.

**Quick start (OPS-02, DEC-31):** run `npm run dev` from the repo root; run `npm run setup` once on a new machine. Ollama is optional to start the app; start it yourself (`ollama serve`) only when you need extraction.

- The repo root has a small private `package.json` whose only dependency is `tree-kill` (run `npm install` in the root once). `npm run setup` runs `python -m pip install -r backend/requirements.txt` and `npm install` in `frontend/`, then creates the root `.env` from `.env.example` if it is missing and tells you to fill it in (it never overwrites an existing `.env`).
- `npm run dev` (`scripts/dev.mjs`) starts three processes: the backend (`<PYTHON> -m uvicorn main:app --reload --port <BACKEND_PORT>` in `backend/`), the extraction worker (`<PYTHON> -m worker` in `backend/`, T1.3) and the frontend (`npm run dev` in `frontend/`). It has nothing to do with Ollama: it never checks for, starts or stops it.
- Before starting it checks: Python is available, the root `.env` exists, `frontend/node_modules` exists, and both ports are free. Each failed check prints a one-line fix (for a busy port: the PID and `taskkill /PID <pid> /T /F`) and nothing is started.
- **Ollama is optional (T0.2a).** The backend starts with Ollama stopped and never launches it; nothing in the codebase spawns a process. `GET /health/llm` returns `{"status": "ok" | "unavailable", "model": <name>, "model_found": bool}` by calling Ollama's `/api/tags` with a 3 s timeout (`backend/services/llm_health.py`; always HTTP 200). The Course Policy and Question Paper uploads make the same check right before extracting: Ollama unreachable → 503 "AI service is not running. Start Ollama (ollama serve) and try again."; model missing → 503 "Model <name> not found in Ollama. Check OLLAMA_MODELS or run: ollama pull <name>." Nothing is extracted or saved in either case. The class wizard's step 2, "Replace course policy" and the Question Paper extract/replace show that message under "AI service unavailable" with a Retry button.
- Log lines are prefixed with a coloured `[backend]` / `[worker]` / `[frontend]`. Once the backend answers on `/docs` (waits up to 60 s) both URLs are printed. Ctrl+C, closing the terminal, or any of the three exiting stops all three. To run the worker by hand: `cd backend`, then `python -m worker`.
- Ctrl+C, closing the terminal, or either process exiting kills both process trees and prints what stopped. A second Ctrl+C forces exit.
- Machine-specific settings for the scripts live in the root `.env` ("Dev script" group): `PYTHON` (default `python` on Windows, `python3` elsewhere), `BACKEND_PORT` (8000), `FRONTEND_PORT` (3000). A non-default `BACKEND_PORT` is passed to the frontend as `NEXT_PUBLIC_API_BASE_URL`; a non-default `FRONTEND_PORT` is blocked by the backend's CORS list (S-11).
- `frontend/next.config.ts` pins `turbopack.root` and `outputFileTracingRoot` to the `frontend/` folder, so the root `package.json` / lockfile cannot be mistaken for the workspace root (which causes the "React Client Manifest" error).

**Troubleshooting:**
- *Port busy:* run the `taskkill /PID <pid> /T /F` command that `npm run dev` prints; an earlier backend or frontend is usually still running.
- *"AI service is not running" when extracting:* start Ollama (`ollama serve`) and press Retry; `GET /health/llm` shows what the backend sees.
- *Ollama shows no models:* check `OLLAMA_MODELS`. It must point at the folder holding the models and be set for the terminal that runs `ollama serve`; pull the model (`ollama pull qwen2.5:7b`) only if it really is missing.
- *Frontend stuck* (blank page, endless compiling, "React Client Manifest" error): stop `npm run dev`, delete `frontend/.next`, start again.
- *Pages empty / worker errors after pulling* (no assessments shown, "Server error", the worker logging "Database schema is behind the code"): a migration was not applied. From `backend/`: `python -m alembic upgrade head`, then restart the backend and the worker. The backend and the worker log one WARNING at startup when the database is behind (NEW-23), and any statement error while it is behind is reported that way (NEW-24).

The manual steps below are what the two scripts run.

**Backend:**
```powershell
cd backend
# Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate
# Install dependencies
python -m pip install -r requirements.txt
# Settings come from the .env in the repository root (copy .env.example to .env and fill it in)
# Run migrations
python -m alembic upgrade head
# Start the server
python -m uvicorn main:app --reload --port 8000
```

**Frontend:**
```powershell
cd frontend
npm install
# Settings come from the same root .env (the NEXT_PUBLIC_* variables)
npm run dev
# Starts on http://localhost:3000
```

**Ollama:**
```powershell
ollama pull qwen2.5:7b
ollama serve
```

**Ports:** backend on 8000, frontend on 3000, Ollama on 11434.

⚠ Note: the root `.env` is `.gitignore`d (`.env` and `.env.*` are ignored, `.env.example` is not). The old `backend/.env` was never committed either (the `environment-setup.md` claim that credentials were committed was verified to be inaccurate by `git log --all`).

### 2.6 Running tests

Tests run with `pytest` from the repository root:
```powershell
python -m pytest backend/tests -q
```
- **Database isolation:** All tests use `DATABASE_URL` via the `db_session` fixture in `backend/tests/conftest.py`. Each test runs inside a connection with a nested savepoint (`join_transaction_mode="create_savepoint"`). When the test completes, the outer transaction is rolled back, guaranteeing zero residual rows in the database.
- **LLM isolation:** Tests do not require or call Ollama. There is no startup Ollama check any more (T0.2a); `conftest.py` makes the per-extraction availability check answer "ok", and `FakeLLMProvider` intercepts CP and QP calls to return recorded synthetic JSON responses from `backend/tests/fixtures/`.
- **Data factories:** Helper factories (`make_user`, `make_course`, `make_class`, `make_assessment`, `make_questions`) in `conftest.py` eliminate repetitive model boilerplate across tests. Marks go in through the template (T3.2): `template_file(client, assessment_id, rows)` downloads the template, fills in the rows (or two students with half marks when `rows` is omitted) and returns the `files=` argument; `fill_template` does the filling; templates are signed with a fixed test key (autouse `template_signing_key`).
- **Timeouts:** `pytest-timeout` (in `requirements-dev.txt`) — run with e.g. `--timeout=300`. No test sleeps for real.
- **Sign-in isolation:** Tests never call Supabase. `conftest.py` signs tokens with a throwaway test key (`make_token`) and points token verification at it. The `client` fixture is signed in as a default FACULTY teacher who owns everything `make_course` creates; `client_for(user)` gives a client signed in as anyone else (`client_for(None)` sends no token).
- **Filter by your own ids:** the tests run against the real database, whose rows outside the test stay visible (the audit log is append-only and keeps every entry from browser testing; jobs, users and courses from real use are there too). Every query a test reads or counts filters by the test's own ids — the assessment, policy, class or user it made (`AuditLog.entity_id` / `class_id`, `Job.class_id` …) — never "all qp.set_add rows" or a global `count()`.
- **Warnings:** `backend/pytest.ini` hides third-party DeprecationWarnings only (pycel's old `ast` API, starlette / anyio, FastAPI's `on_event` used by the startup schema check); warnings from our own code still show.

### 2.7 Resetting data

To wipe all application data before a demo or clean test runs, execute:
```powershell
python backend/scripts/reset_data.py
```
- **Safety gates:** Displays the database host and current row count for every table in the public schema. Requires explicitly typing `"RESET"` to proceed; any other input safely aborts without changes.
- **Behavior:** Executes `TRUNCATE TABLE ... RESTART IDENTITY CASCADE` on all tables except `alembic_version` (preserving table schemas, columns, migrations, and constraints). Also removes all generated report files in `REPORTS_DIR`.

### 2.8 Authentication (T1.1)

**Sign-in.** Supabase Auth, email + password. The browser signs in with the Supabase client (`frontend/lib/supabase.ts`) and gets an access token. `services/apiClient.ts` sends it as `Authorization: Bearer <token>` on every request. All data still goes through FastAPI; the frontend uses Supabase for sign-in only.

**Checking the token (backend).** `backend/auth/tokens.py` accepts a token only when its signature, expiry, issuer (`{SUPABASE_URL}/auth/v1`) and audience (`authenticated`) are all right. Signing keys come from `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` (cached for 10 minutes). The legacy shared secret (HS256) is accepted only when `SUPABASE_JWT_SECRET` is set. `iat`, `nbf` and `exp` are checked with 60 s leeway (`CLOCK_SKEW_SECONDS`), so a PC clock a few seconds behind Supabase's does not refuse fresh tokens (NEW-10). `auth/dependencies.py` has the `current_user` dependency: no token or a bad token → 401, and every 401 logs one WARNING line `401 <method> <path>: <reason>` (e.g. "token expired", "issuer mismatch", "JWKS fetch failed", "user deactivated"; never the token). A new person whose email already belongs to another `users` row gets 409 with a clear message. It is declared on the whole `/api/v1` router and on each route. `/health/db` and `/health/llm` are public.

**Users and roles.** The `users` table has one row per person: `id` (the Supabase auth user id), `email`, `full_name`, `role`. The row is created by an admin in the admin panel, or on a person's first authenticated request, always as FACULTY. The role is never read from the token; only the seed script or a database edit makes someone ADMIN. `GET /api/v1/me` returns the current user.

| Role | Sees and changes |
|---|---|
| ADMIN | Everything, including courses with no owner |
| FACULTY | Only the courses they own, and everything under them |

**Ownership rule (DEC-36).** A course belongs to one user (`courses.owner_id`); creating a course makes you its owner. Classes, course policies, assessments, questions, marks, calculations, reports, delete-impact counts, by-slug lookups and dashboard totals all follow the course. Every service function receives the acting user and checks through `backend/services/access.py`. Anything outside the user's scope answers **404, not 403**, with the same message as an id that does not exist, so ids and slugs cannot be probed. Course `code` and `slug` are unique per owner.

**Frontend.** `AuthProvider` (in the `(teacher)` layout) is the route guard: without a session the browser goes to `/login`; a signed-in user who opens `/login` goes to `/dashboard`. It loads the user from `/me` for the Navbar and the profile page. The Navbar's profile icon opens `/profile` (a page, not a modal — UX-07): name, email, role, member since, change password (Supabase `updateUser`) and sign out; it links to `/help`, a searchable FAQ (`constants/faq.ts`). Colours come from theme tokens in `app/globals.css` (`--color-primary` is the brand red `#C8102E`; DEC-39), never from hex values in components. `apiClient.ts` retries a 401 once with a refreshed token, then signs out and goes to `/login`. All API calls and downloads go through `apiClient.ts` (base URL + token): files with `apiDownload(path, fallbackName)`, which saves the backend's file name (Content-Disposition, exposed by CORS) and shows the backend's error message, else "Download failed (HTTP <status>)" (M2.7a, NEW-25). `DataProvider` is mounted per user and unmounted on sign-out, so the next user never sees the previous user's data.

**Row Level Security.** The anon key is public, and Supabase exposes every table through its own REST API. Migration `d5c2a8f4e961` turns RLS on for every table with no policies, so the anon key can read and write nothing. The backend connects as the tables' owner and is not affected.

**Admin panel (T1.6, DEC-44).** An ADMIN manages accounts and course ownership in the app, at `/admin`; nobody needs the Supabase dashboard or the database for it.

- *Who may use it.* Every `/api/v1/admin/*` route runs behind `require_admin` (`backend/routes/admin.py`): an ADMIN gets through, anyone else gets 404 — the same answer as for anything outside their scope. The page itself sends a non-admin to `/dashboard`. The "Admin panel" link (lucide `ShieldCheck`) is shown only to admins: on the profile page and next to the avatar in the navbar.
- *The Supabase side.* Sign-in accounts live in Supabase Auth, so the backend calls its Admin API through `backend/auth/admin_client.py` with `SUPABASE_SERVICE_ROLE_KEY`: create a confirmed user, set a password, ban / unban, delete. That key is used only there (and by the seed script); the browser never has it. The key and passwords are never logged. If the key is missing or Supabase cannot be reached, the action answers 502 and nothing is changed. `services/admin_service.py` makes the Supabase call first and then writes the `users` row and the audit entry in one transaction.
- *Temporary passwords.* "Add faculty" (`POST /admin/users`) and "Reset password" (`POST /admin/users/{id}/reset-password`) generate a 14-character password (letters, digits and a symbol, no look-alike characters). It is returned in that one response and shown once in the dialog with a Copy button; it is stored nowhere — not in the database, the logs or the audit log — so closing the dialog loses it and the only way forward is another reset. Both set `users.must_change_password`.
- *First sign-in.* `GET /me` returns `must_change_password`. While it is true, `AuthProvider` shows only `/profile` (every other page redirects there), where the password card is a required "Set a new password" form. When Supabase has accepted the new password (`updateUser`), the page calls `POST /me/password-changed`, which clears the flag, and the rest of the app opens. The backend enforces it too: while the flag is true, `current_user` answers 403 `{"error": {"type": "PasswordChangeRequiredError", "message": "Password change required"}}` on every `/api/v1` route except `GET /me` and `POST /me/password-changed`. `services/apiClient.ts` turns that 403 into a redirect to `/profile`, which also covers a user whose password an admin reset while they were signed in.
- *Deactivating.* `POST /admin/users/{id}/deactivate` bans the account in Supabase (no new sign-in, no session refresh) and sets `users.is_active = false`. `current_user` then answers 401 to every request of that user, even with an access token that has not expired yet, and the frontend signs them out. Their courses and data stay. `/reactivate` undoes both.
- *Deleting.* Only a user who owns no courses can be deleted (409 "Transfer their N courses first."). The sign-in account and the `users` row go, and the id is recorded in `deleted_users`: an access token of theirs that has not expired yet (up to an hour) gets 401, and the first-request rule never recreates their row; the audit entries of what they did stay, under their email.
- *Transferring a course.* `POST /admin/courses/{id}/transfer {new_owner_id}` changes `courses.owner_id`; the new owner must be an active user. Everything under the course goes with it and the old owner gets 404 for it from then on. If the new owner already has a course with the same URL slug, the moved one gets "-2" (`models/slugs.py`); the same course code twice is refused with 409.
- *Never without an admin.* An admin cannot deactivate, delete or demote themself, and the last active ADMIN cannot be deactivated, demoted or deleted by anyone (409 with a message that says which rule).
- *Last sign-in.* `users.last_sign_in_at` is copied from the issue time of the access token on a request, and written at most once an hour per user; the Users table shows it.
- *Audit.* Every action writes an entry — `admin.user.create`, `.update`, `.deactivate`, `.reactivate`, `.reset_password`, `.delete`, `admin.course.transfer` — with the changed fields and never a password (§2.10).
- *The page.* Three tabs: **Users** (table with search, role and status filters; "Add faculty"; per-row menu: Edit, Reset password, Deactivate / Reactivate, Delete with a typed-email confirmation), **Courses** (every course with its owner and class count; "Transfer"), **Activity** (the whole audit log from `GET /audit` with user, action, course and date filters and "Load more").


**Supabase setup (once per project).**
1. Supabase dashboard → Authentication → Sign In / Providers: keep Email on. Turn "Allow new users to sign up" off so only seeded or invited people have accounts.
2. Project Settings → API: copy the Project URL and the anon key into the root `.env` (`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and the Project URL again as `SUPABASE_URL`).
3. Add the service-role key to the root `.env` (`SUPABASE_SERVICE_ROLE_KEY`): the admin panel needs it. For the seed script also add a dev password (`DEV_SEED_PASSWORD`, at least 8 characters).
4. Apply the migration, then seed:

```powershell
cd backend
python -m alembic upgrade head
python scripts/seed_users.py
```

**Seed script (dev only).** `backend/scripts/seed_users.py` creates five accounts in Supabase Auth through the Admin API and their rows in `users`, all with the password from `DEV_SEED_PASSWORD` (never hardcoded): Admin User `admin@attainx.test` (ADMIN); Priya Sharma `priya@attainx.test`, Rahul Mehta `rahul.faculty@attainx.test`, Ananya Iyer `ananya.faculty@attainx.test`, Karan Desai `karan.faculty@attainx.test` (FACULTY). It then gives every course without an owner to Admin User. It is safe to run again (existing accounts get their password and name reset) and refuses to run when `ENV=production`.

### 2.9 Background extraction jobs (T1.3, DEC-40)

Course Policy and Question Paper extraction takes minutes, so it does not run inside the upload request.

**Upload = queue a job.** `POST /classes/{id}/course-policy` and `POST /assessments/{id}/questions` (first upload and replace) run every check that can turn the request away — the class / assessment exists and belongs to the user (else 404), the file is a PDF (415) of at most 20 MB (413), a second plain QP upload (409), Ollama reachable and the model present (503, as in T0.2a) — then write the file to `JOB_TMP_DIR/<job id>.pdf`, insert a `queued` row in `jobs` and answer `202 {"job_id": …}`. If the class (CP) or assessment (QP) already has a queued or running job the answer is 409; a QP upload is also refused with 409 while the class's Course Policy is being extracted, because that replace deletes the class's assessments. Code: `backend/services/job_service.py`.

**The worker** (`python -m worker`, `backend/worker/runner.py`) is a separate process running one loop, one job at a time (the GPU fits one extraction):

1. Running jobs without a heartbeat for 10 minutes are stale (their worker died): the first time they go back to `queued`, the second time they are `failed` with "Extraction stopped unexpectedly. Please try again."
2. The oldest queued job is claimed with `SELECT … FOR UPDATE SKIP LOCKED` and marked `running` (`attempts` + 1).
3. The file is extracted with no database session open. Each step is written to the job (`step`, `step_index`) in a short session of its own, and a background thread refreshes `heartbeat_at` every 30 s.
4. The result is saved with the same persist / replace code as before (`services/course_policy_service.persist_course_policy`, `services/question_service.persist_questions`) and the job is marked `succeeded` with its `result` — all in one transaction. Any error rolls that transaction back and the job becomes `failed` with a user-safe `error`, so a failed job never leaves partial data and a failed replace deletes nothing.
5. The temp file is deleted. Files no job points to are swept from the temp folder after an hour.

Stopping the worker with Ctrl+C hands the running job back to the queue. If the worker is not running, uploads simply stay queued.

**Reading a job.** `GET /api/v1/jobs/{id}` returns `status` (`queued` | `running` | `succeeded` | `failed`), `step`, `step_index`, `steps_total`, `steps`, `error`, `result` and `elapsed_seconds`. The uploader, the owner of the class and admins can read it; anyone else gets 404. `GET /classes/{id}/jobs/active` and `GET /assessments/{id}/jobs/active` return the queued or running job; else the latest **failed** job that has not been dismissed (T2.5, DEC-74); else `null`. `POST /jobs/{id}/dismiss` (same access as reading it; 409 while queued or running) sets `dismissed_at`; saving a newer course policy or question paper — extracted, or entered by hand — dismisses the older failures of the same class / assessment (`workflow.supersede_failed_jobs`), so a failure is only shown while it is the latest word. Results: a CP job → `course_policy_id`, `validation`, `created_assessments`, `assessment_warning`; a QP job → `assessment_id`, `question_ids`, `question_count`, `validation`.

**Frontend.** `hooks/useJob.ts` follows a job, reading it every 2 s until it has finished (one poller per job id, shared by everything on the page that watches it). The class wizard's step 2, the "Replace course policy" dialog, and the Question Paper card and its replace dialog show the job's steps (done ✓ / running spinner / pending) and the elapsed time, with the notice "You can leave this page — extraction continues in the background."; nothing blocks closing the dialog or the tab. On load, pages ask the `/jobs/active` endpoints and re-attach to a job that is still going. `DataProvider` watches Course Policy jobs itself, so a class becomes active and gets its assessment cards even if the teacher has moved to another page; a draft class with a running job shows "Extracting…" in the Setup incomplete list. A failed job shows its error with Retry (after a reload the browser no longer has the file, so it has to be chosen again); since T2.5 it is shown after a reload or in another browser too, until dismissed, with "Upload again", "Enter manually" and "Dismiss" (`useClassPolicyJob().dismiss`, `services/jobs.dismissJob`).

### 2.10 Audit log (T1.5, DEC-43)

Every write leaves one row in `audit_log`: who did it, what, when, a short summary and what changed.

**Writing.** There is one helper, `backend/services/audit.py`: `record(db, user, action, entity, before=None, after=None, summary=..., course_id=..., class_id=...)`. The service function that makes a change calls it in the same transaction (it only adds and flushes; the route or the worker commits), so an entry exists exactly when its change was saved — a refused request or a failed job leaves none. `entity` is the Course, Class, Assessment or CoursePolicy the action is about; the helper works out `course_id` and `class_id` from it.

| Action | Written by | Entry is about | before / after |
|---|---|---|---|
| `course.create` / `.update` / `.delete` | `course_service`, `cascade_delete` | the course | created fields; changed fields only; on delete the name and the counts of what went with it |
| `class.create` / `.update` / `.delete` | `class_service`, `cascade_delete` | the class | same |
| `assessment.create` / `.update` / `.delete` | `assessment_service`, `cascade_delete` | the assessment | same |
| `cp.upload` / `cp.replace` | `course_policy_service.persist_course_policy` (run by the worker) | the course policy | counts of COs / POs / PSOs, ids of the created assessment cards, file name; on replace the old policy id and the counts of what was deleted |
| `qp.extract` / `qp.replace` | `question_service.persist_questions` (run by the worker) | the assessment | question count and ids, file name; on replace the counts of what was deleted |
| `marks.upload` / `marks.replace` | `marks_upload_service` | the assessment | marks upload id, number of students and marks, file name; on replace the counts of what was deleted |
| `cp.manual_create` / `qp.manual_create` | `course_policy_service.create_manual_course_policy`, `question_service.start_manual_question_paper` (T2.5) | the course policy / the assessment | CP: the new policy id, course name and code, whether a draft class was activated; QP: when manual entry started |
| `cp.verify` / `cp.unlock`, `qp.verify` / `qp.unlock` | `course_policy_service`, `question_service` | the course policy / the assessment | review status before and after (`cp.unlock` / `qp.unlock`, admin only: also who verified it and when). `cp.reopen` (T2.2b) and `qp.reopen` (T2.3) are no longer written; old entries still show |
| `cp.edit` | `course_policy_edit_service` (T2.1) | the course policy | the edited item (`item`, id, code) and its changed fields (a verified policy is locked, so no edit removes a verification any more) |
| `course.update` from a CP edit | `course_policy_edit_service._sync_course` (T2.2b) | the course (filed under the class) | the renamed fields and the new slug |
| `qp.edit` | `question_edit_service` (T2.1) | the assessment | question / group ids and numbers and the changed fields (order: the id lists); a verified paper is locked (T2.3), so no edit removes a verification any more |
| `attainment.generate` | `attainment_calc_service` | the assessment | calculation id, marks upload id, number of COs and questions |
| `report.download` | `report_service.download_report` | the assessment | report id, calculation id |

Also written: `qp.delete`, `marks.delete`, `attainment.delete`, `report.delete` (the remaining delete endpoints) and one `assessment.create` per card made by "Create assessments from course policy". Rules: a delete of a course or class is one entry (not one per thing inside it), and the cards a course policy creates are part of its `cp.upload` / `cp.replace` entry; an edit that changes nothing writes nothing; simple edits store only the changed fields; bulk data stores counts and ids — never a mark sheet, a mark or a student's name.

**Who.** The signed-in user; for a background job the job's owner (the worker has no signed-in user). `actor_email` is copied into the entry so it survives the user.

**Request id.** The HTTP middleware in `main.py` gives every request a UUID, returns it in the `X-Request-ID` response header (exposed through CORS) and the helper stores it on each entry the request writes. Entries written by the worker have none.

**Append-only and deletes.** A database trigger rejects UPDATE and DELETE on `audit_log` (database.md §2.2). Entries have no foreign key to the course, class or item they describe, so deleting those leaves the history in place; an admin can still read it.

**Reading.** `GET /api/v1/classes/{id}/audit` (everything in the class: the class, its course policy, its assessments) and `GET /api/v1/assessments/{id}/audit` are for the owner and admins (anyone else 404). Both are newest first with `?limit=` (default 20, max 100) and `?before=`; the answer is `{"items": [...], "next_before": <time or null>}`, and `next_before` is passed back as `before` for the next page. `GET /api/v1/audit` is the whole log for admins only (anyone else 404), with the filters `actor` (user id), `action`, `course`, `date_from`, `date_to`; it is there for the admin panel (T1.6). Each entry carries `actor_name`: the user's current name, else the saved email, else "System".

**Frontend.** `components/shared/HistoryPanel.tsx` is a collapsible "History" card, collapsed by default, on the class page and at the bottom of the assessment workspace. Opening it reads the last 20 entries (again on every opening) and shows them as a timeline: an icon per kind of action, the summary, who, and a relative time ("2 h ago") with the exact time on hover; "Load more" reads the next page.

### 2.11 Upload hardening and security limits (T5.1, DEC-78)

Upload boundaries are hardened across API endpoints, background jobs, worker loops, and synchronous parsing (`backend/services/upload_security.py`):

1. **Magic byte signatures (415):** Checked before storing or queueing.
   - Course Policy and Question Paper PDFs must start with `%PDF-` bytes (`PayloadTypeError`: "Only PDF files are accepted.").
   - Student marks workbooks must be valid ZIP archives containing `xl/workbook.xml` (`PayloadTypeError`: "Only .xlsx files are accepted.").
2. **Size and zip-bomb caps (413):**
   - Overall upload payload cap: 20 MB (`MAX_UPLOAD_MB=20`, `PayloadTooLargeError`).
   - `.xlsx` files: Zip entries are inspected without extracting. Rejects archives with total uncompressed size > 50 MB (`MAX_XLSX_UNCOMPRESSED_MB=50`), any single entry compression ratio > 100:1, or > 1000 zip entries (`PayloadTooLargeError`).
   - PDF files: Counted cheaply via `pdfplumber` / page count tokens; rejects PDFs exceeding 30 pages (`MAX_PDF_PAGES=30`, `PayloadTooLargeError`).
3. **Execution timeouts:**
   - Worker extraction jobs running longer than 30 minutes (`JOB_TIMEOUT_MINUTES=30`) are failed during heartbeat inspection (`runner.requeue_stale_jobs`) with `"Extraction took too long. Try again or enter it manually."`.
   - Reading the marks template in the request handler is guarded with a 60-second timeout (`MARKS_PARSE_TIMEOUT_SECONDS=60`); exceeding this raises `ParsingFailureError` (422 "Reading the marks file took longer than 60 seconds. Check the file and try again."). Since T3.2 the heuristic parser is not on any route.
4. **Filename sanitization:** Uploaded filenames are stripped of path traversal characters (`..`, `/`, `\`), null bytes (`\x00`), and control characters (ASCII < 32 or 127), and trimmed to at most 200 characters. Sanitized names are stored for display and audit logging only. All temporary files in `JOB_TMP_DIR` are strictly named using the job UUID (`<job_id>.pdf`), never the user-supplied filename.
5. **Per-user rate limits (429):**
   - Max 10 uploads per rolling 60-second window per user ID (`UPLOADS_PER_MINUTE=10`, `RateLimitExceededError`: "Too many uploads, please wait a minute.").
   - Max 3 active (queued or running) extraction jobs per user ID across classes and assessments (`MAX_ACTIVE_JOBS_PER_USER=3`, `RateLimitExceededError`: "You already have 3 extractions running.").
6. **Environment configuration:** All limits are loaded from the root `.env` via typed getters in `backend/config.py` with safe defaults and documented in `.env.example`.

### 2.12 Database unavailable (T3.2 fix)

`database.py` creates the engine with `connect_args={"connect_timeout": 5}` (`DB_CONNECT_TIMEOUT_SECONDS`), `pool_pre_ping=True` and `pool_timeout=10`. `main.py` maps SQLAlchemy `OperationalError`, `InterfaceError` and pool `TimeoutError` — raised anywhere, including the sign-in dependency — to **503** `{"error": {"type": "DatabaseUnavailableError", "message": "Database unavailable, please try again"}}` (statement errors such as `IntegrityError` are not caught there). The frontend shows that message with **Retry** instead of loading skeletons: the sign-in gate (`AuthProvider`, Retry / Sign out), and the dashboard and class page (`LoadErrorBanner`, Retry reloads the data); `apiClient.isDatabaseUnavailable(err)` recognises it.

**Honest database errors and the schema check (M2.4b, NEW-23):** only a connection-level error (`OperationalError`, `InterfaceError`, `DisconnectionError`, a pool `TimeoutError`) is 503 "Database unavailable, please try again". A statement naming a column or table the database does not have (`ProgrammingError`, SQLSTATE 42703 / 42P01 / 42883 — a migration was not applied) is 500 "Server error" and one ERROR in the log: "Database schema is behind the code: run python -m alembic upgrade head". Any other database error is the generic 500. The client never sees SQL or the driver's text. `services/db_errors.py` decides (`is_connection_error`, `is_schema_error`, `log_database_error`); `main.py` has a `DBAPIError` handler next to the 503 one; the CP / QP upload routes re-raise non-connection errors instead of turning them into 503; the worker's `user_safe_error` gives "Server error" for them (and logs the schema line).

**A missing migration through any statement error; the worker loop (M2.6, NEW-24):** a missing column can surface as another error (`jobs.mode` missing made Postgres answer WrongObjectType "WITHIN GROUP is required…", not UndefinedColumn). So on ANY `ProgrammingError`, `db_errors.is_schema_error` also asks whether the database is behind (`schema_behind_cached`: alembic_version vs the code's head, read at most once a minute, 2 s connect timeout, unreachable → no): behind → the ERROR "Database schema is behind the code: run python -m alembic upgrade head" and 500 "Server error"; otherwise the handling above. The worker loop (`runner.run_loop` / `LoopErrors`) logs the first of a run of identical errors with its traceback, then one line "Worker error repeated (N times): <Type>: <first line>", backing off 2 s → 4 → 8 … → 60 s and resetting after a loop without error; while the schema is behind it logs the alembic line and waits 60 s between checks.

At startup the API (a startup event) and the worker (`run_forever`) each run `check_schema_version` once on a background daemon thread: read `alembic_version` with a 2 s connect timeout and compare with the code's head revision (`alembic.script.ScriptDirectory`). Behind (the database is at an older revision this code knows) → one WARNING with the command; equal, unknown (newer / other branch) or unreachable → nothing. Startup never waits for it.

## 3. Known issues

- **B-16** — Upload routes block the event loop for minutes during LLM extraction. → fixed for CP and QP by [PLAN.md T1.3](PLAN.md) (DONE 2026-10-12): they are background jobs. The marks upload still parses its Excel file inside the request.
- **B-19** — The API refuses to start unless Ollama is running. → fixed by [PLAN.md T0.2a](PLAN.md) (DONE 2026-10-12)
- **B-23** — `requests` is missing from requirements; no pinned versions; `.xls` needs `xlrd` not listed. → [PLAN.md T0.1](PLAN.md)
- **S-01** — No login or permission checks on any endpoint. → fixed by [PLAN.md T1.1](PLAN.md) (DONE 2026-10-12)
- **S-02** — API key is publicly visible in browser JavaScript. → fixed by [PLAN.md T1.1](PLAN.md): the API key is removed (DONE 2026-10-12)
- An ADMIN who opens `/<slug>` when two owners use the same course slug gets their own course, else the oldest one. → [PLAN.md T1.1](PLAN.md) (known limit)
- **S-03** — Legacy endpoints bypass the API key entirely. → [PLAN.md T0.9](PLAN.md)
- **S-04** — No rate limits or concurrency caps on LLM work. → fixed by [PLAN.md T5.1](PLAN.md) (DONE 2026-10-15): 10 uploads/min and max 3 active extraction jobs per user (429).
- **S-05** — File checks look only at extension; zip bombs and unbounded PDFs. → fixed by [PLAN.md T5.1](PLAN.md) (DONE 2026-10-15): magic bytes (%PDF-, xl/workbook.xml), 50 MB uncompressed .xlsx cap, 100:1 ratio, 1000 entries, 30-page PDF cap, 30-min job timeout, 60-s marks parse timeout, sanitized display filenames.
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
| 2026-10-12 | T1.1 (DEC-36, DEC-37): login and ownership. Supabase Auth; `backend/auth/` verifies access tokens (JWKS) in `current_user` on every `/api/v1` route; `users` table and `courses.owner_id`; services take the acting user and answer 404 outside their scope (`services/access.py`); `GET /api/v1/me`; API key removed; RLS on every table; `scripts/seed_users.py`. Frontend: `/login`, `AuthProvider` route guard, bearer token + 401 handling in `apiClient.ts`, real profile and Sign out. New §2.8 Authentication. | PLAN.md T1.1 |
| 2026-10-12 | Config cleanup (DEC-38): one root `.env` for backend, frontend and dev scripts; root `.env.example` is the only committed template. `backend/config.py` loads it with python-dotenv (also used by `alembic/env.py`, the two scripts and `tests/conftest.py`); `frontend/next.config.ts` loads it with `@next/env` and keeps only `NEXT_PUBLIC_*`; `scripts/env.mjs` reads it instead of `.env.dev`; `npm run setup` creates it from the template. `backend/.env`, `backend/.env.example`, `frontend/.env.local.example` and `.env.dev.example` deleted; `OLLAMA_MODELS` moved out to Windows (`setx`). | DEC-38 |
| 2026-10-12 | UI tweaks: centered /profile and /help columns (max-w-[720px]), diagonal gradient for dark stats/info cards (#334155 to #172B4D), profile avatar and clickable card hover border switched to accent blue token (--color-accent-blue: #2457A7). | UI pass |
| 2026-10-12 | T1.3 (DEC-40): CP and QP extraction are background jobs. Uploads queue a job and answer `202 {job_id}`; the new worker process (`python -m worker`, `backend/worker/`) runs them one at a time and reports steps; `GET /jobs/{id}` and the two `/jobs/active` endpoints; `JOB_TMP_DIR`; `npm run dev` starts the worker as a third `[worker]` process; frontend `useJob` hook with real step lists and re-attach on load. Source file storage (T1.4) dropped (DEC-41). | PLAN.md T1.3 |
| 2026-10-13 | T1.5 (DEC-43): append-only audit log. `services/audit.record` is called in the same transaction as every write; `X-Request-ID` on every response; `GET /classes/{id}/audit`, `GET /assessments/{id}/audit`, admin `GET /audit`; collapsible "History" panel on the class page and the assessment workspace. | PLAN.md T1.5 |
| 2026-10-13 | T1.6 (DEC-44): admin panel. ADMIN-only `/api/v1/admin/*` (users, temporary passwords, deactivate / reactivate, delete, course transfer) backed by the Supabase Auth Admin API wrapper `auth/admin_client.py`; `must_change_password` and `POST /me/password-changed`; deactivated users get 401; frontend `/admin` with Users, Courses and Activity tabs and the forced "Set a new password" on the profile page. `SUPABASE_SERVICE_ROLE_KEY` is now used by the running backend. | PLAN.md T1.6 |
| 2026-10-13 | T1.6 security follow-up: the backend refuses (403) every route but `/me` and `/me/password-changed` while a temporary password is in use; `deleted_users` keeps a deleted user's still-valid token out (401) and their row from being recreated. | PLAN.md T1.6 |
| 2026-10-14 | T2.1: error bodies may carry `error.details`; new `InvalidInputError` → 422; audit actions `cp.edit` and `qp.edit` for the review edit APIs. | PLAN.md T2.1 |
| 2026-10-14 | T2.2 / UX-08 / UX-05: new route `[courseSlug]/[classSlug]/course-policy` and `components/review/`; `apiPut` and `ApiError.details` in `apiClient.ts`; `course-policy` reserved as an assessment slug; brand red `#B22222` (DEC-50); card gradient dark top-left → base bottom-right from one base colour (DEC-51); close × hover in CSS only, transitioning `transform` alone. | PLAN.md T2.2, UX-05, UX-08 |
| 2026-10-14 | T2.2b: `POST /course-policies/{id}/unlock` (admin only) and the CP lock (409 on edit / re-verify / reopen / replace of a verified CP); `DataProvider.refreshCourse`; `useRouteRecords` `subPath`; review page bottom bar fixed with matching `<body>` padding; close × 200 ms ease-out. | PLAN.md T2.2b |
| 2026-10-14 | T2.2c (DEC-57–DEC-62): layout flex ensures site footer sits at the bottom of the page (`layout min-h-screen`, `main flex-1`); step bar is sticky at the bottom of the main content (`sticky bottom-0 z-20 mt-8`); per-step/row Save buttons removed ("Looks correct, next" saves all pending edits of that step); CP academic year overrides class's (audited as `class.update`), single academic year field; course sync name and code only; assessment type ICA added and total rows generate marks-only cards; scheme edits sync cards with no data; "i-verify" confirmation; redirect to class dashboard after verify; mapping strength 1–3. Migration `c8f1b2d3e4a5` written (cascade on foreign key constraint). | PLAN.md T2.2c |
| 2026-10-15 | T2.3: `POST /assessments/{id}/questions/unlock` (admin only) and the QP lock (409 on edit / re-verify / reopen / delete / replace of a verified paper); `qp.unlock` audit action; `Modal` gains size `full` (≈90vw × 90vh), `titleExtra`, `headerBelow`, and Escape closes only the top dialog; `HistoryPanel` `refreshKey`; page background token `--color-page` (`bg-page`) replaces the hard-coded `#F3F4F6` behind the CP review step bar; shared `ReviewSteps` / `ReviewConfirmModals` used by both reviews. | PLAN.md T2.3 |
| 2026-10-15 | T2.5: `POST /jobs/{id}/dismiss`; the `/jobs/active` endpoints also return the latest failed, not dismissed job; `POST /classes/{id}/course-policy/manual`, `POST /assessments/{id}/questions/start-manual`; audit actions `cp.manual_create` / `qp.manual_create`. | PLAN.md T2.5 |
| 2026-10-15 | T5.1 (DEC-78): upload hardening (fixes S-04, S-05). File signature enforcement (%PDF-, xl/workbook.xml -> 415); size caps (20 MB upload, 50 MB uncompressed xlsx, 100:1 compression ratio, 1000 zip entries, 30 PDF pages -> 413); time limits (30-min job timeout fails with user message, 60-s marks parse timeout -> 422); filename sanitization (temp files use job UUID); per-user rate limits (10 uploads/min, 3 active jobs -> 429). | PLAN.md T5.1 |
| 2026-10-16 | T3.2: `GET /assessments/{id}/marks-template.xlsx`, `POST …/marks-uploads?dry_run=` (strict template only); `TEMPLATE_SIGNING_KEY` (generated by `npm run setup`), `Content-Disposition` exposed through CORS for the template's file name; database connect timeout 5 s / pool timeout 10 s and 503 "Database unavailable, please try again" with Retry in the UI (§2.12); `pytest-timeout` added to the dev requirements. | PLAN.md T3.2 |
| 2026-10-21 | NEW-10: login 401 on a second laptop was clock skew; 60 s leeway on token time claims, one WARNING per 401 with the reason, 409 for an email linked to another id. Troubleshooting: one root `.env`, no `.env.local`, same Supabase project in both URLs, requirements in the Python `dev.mjs` uses, PC clock in sync. |
| 2026-10-22 | M2.4b (NEW-23): only connection errors are 503; a missing column / table (migration not applied) is 500 "Server error" with the log line "Database schema is behind the code: run python -m alembic upgrade head"; other database errors the generic 500 (`services/db_errors.py`, `main.py`, upload routes, worker); startup schema check in the API and the worker (background, 2 s, silent when unreachable). |
| 2026-10-22 | M2.6 (NEW-24): any ProgrammingError while the schema is behind (cached check, 60 s) is the schema message + 500; worker loop de-duplicates errors (traceback once, then a count) and backs off 2 → 60 s, 60 s while behind; troubleshooting entry "Pages empty / worker errors after pulling". |
| 2026-10-23 | M2.7a (NEW-25): all API calls and downloads go through `apiClient.ts` (base URL + token); new `apiDownload(path, fallbackName)` for files (class report, per-assessment report, marks template); the class report's raw relative `fetch` removed. | PLAN.md M2.7a |
