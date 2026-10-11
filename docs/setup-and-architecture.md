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

**Frontend routes** use UUIDs in the URL segments (DEC-03), not slugs. Dynamic routes: `/` → `/dashboard`; `/[courseSlug]/[classSlug]` → class detail; `/[courseSlug]/[classSlug]/[assessmentSlug]` → assessment workspace (note: the segment names still say "slug" for historical reasons but now hold UUIDs).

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

## 3. Known issues

- **B-16** — Upload routes block the event loop for minutes during LLM extraction. → [PLAN.md T0.2](PLAN.md)
- **B-19** — The API refuses to start unless Ollama is running. → [PLAN.md T0.2](PLAN.md)
- **B-23** — `requests` is missing from requirements; no pinned versions; `.xls` needs `xlrd` not listed. → [PLAN.md T0.1](PLAN.md)
- **S-01** — No login or permission checks on any endpoint. → [PLAN.md T1.1](PLAN.md)
- **S-02** — API key is publicly visible in browser JavaScript. → [PLAN.md T0.9](PLAN.md)
- **S-03** — Legacy endpoints bypass the API key entirely. → [PLAN.md T0.9](PLAN.md)
- **S-11** — Security headers (CSP, HSTS) and production CORS origins not set. → [PLAN.md T5.4](PLAN.md)
- **OPS-01** — Dev and testing currently hit the Supabase production branch. → [PLAN.md H-4](PLAN.md)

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
