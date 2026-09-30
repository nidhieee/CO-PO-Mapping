# Project Overview: CO-PO Mapping System

This document provides a high-level overview of the AI-based Automated Course Outcome (CO) & Program Outcome (PO) mapping and calculation system codebase.

> **Note to Developers and AI Assistants:** For deep, module-specific architectural details, bug histories, and implementation timelines, please consult the [Living Documentation System in `docs/README.md`](docs/README.md) rather than relying solely on this overview.

## 1. Project Summary
- **Purpose**: A web-based application designed to help teachers manage courses, classes, and assessments, and specifically to calculate and map Course Outcomes (CO) to Program Outcomes (PO). It uses AI (via Ollama) to extract structured data from Course Policies, Question Papers, and Excel mark sheets to automate attainment calculations.
- **Current Status**: 
  - **Backend**: Verified running successfully against a real Supabase database. The session pooler connection is confirmed working, and all tables match Alembic models perfectly with no mismatches. Ollama is installed locally and the `qwen2.5:7b` model is confirmed working for AI extraction.
  - **Frontend**: The developed Next.js UI currently relies entirely on mock data (via React Context). Integration with the backend has not started yet—this is the immediate next step.

## 2. Tech Stack
### Frontend
- **Framework**: Next.js 16.2.9 (App Router)
- **Library**: React 19.2.4
- **State Management**: React Context (`DataProvider.tsx`) with mocked JSON data. No Redux, Zustand, etc., are currently used.
- **Routing**: Next.js App Router (using `app/` directory).
- **Styling**: Tailwind CSS (v4) with standard vanilla CSS (`globals.css`, `dashboard.css`) and `clsx` / `tailwind-merge` for class utility management.
- **Key Packages**: `lucide-react` (icons), `recharts` (charts).

### Backend
- **Language/Framework**: Python with FastAPI (using Uvicorn).
- **Key Packages**: `sqlalchemy` (ORM), `alembic` (migrations), `psycopg[binary]` (PostgreSQL driver), `PyMuPDF` & `pdfplumber` (PDF parsing), `pandas` & `openpyxl` (Excel parsing), `python-multipart` (file uploads).
- **AI Tooling**: Expects a local `ollama` instance running.
- **Database**: PostgreSQL (connected via standard SQLAlchemy URL using the `psycopg` driver). Configuration implies standard Postgres connection rather than a Supabase-specific client library.

## 3. Folder Structure
```text
/
├── backend/                  # FastAPI Application
│   ├── alembic/              # Database migration scripts
│   ├── models/               # SQLAlchemy ORM models (courses, classes, students, etc.)
│   ├── modules/              # Domain-specific AI/processing logic (cp, qp, marks, attainment)
│   ├── routes/               # API endpoint definitions grouped by resource
│   ├── schemas/              # Pydantic validation schemas
│   ├── services/             # Business logic and database operations
│   ├── shared/               # Shared utilities
│   ├── output/               # Generated reports directory (e.g., Attainment_Report.xlsx)
│   ├── main.py               # Application entry point & core processing endpoints
│   ├── config.py             # Environment configuration (.env loader)
│   ├── database.py           # DB connection setup
│   └── requirements.txt      # Python dependencies
│
└── frontend/                 # Next.js Application
    ├── app/                  # Next.js App Router pages and layouts
    ├── components/           # Reusable UI components grouped by feature (dashboard, classes, etc.)
    │   └── providers/        # React Context providers (e.g., DataProvider.tsx)
    ├── hooks/                # Custom React hooks
    ├── lib/                  # Utility functions (e.g., utils.ts for Tailwind)
    ├── mock/                 # Mock JSON data (dashboard.json, classes.json)
    ├── public/               # Static assets (fonts, icons)
    ├── services/             # Intended for API calls (currently empty/unused)
    ├── types/                # TypeScript interface definitions
    └── package.json          # Node dependencies
```

## 4. Frontend Deep Dive
- **Routes / Pages**:
  - `/` -> Redirects to `/dashboard`
  - `/dashboard` -> Main teacher dashboard (stats, course list).
  - `/[courseSlug]/[classSlug]` -> Class detail page.
  - `/[courseSlug]/[classSlug]/[assessmentSlug]` -> Assessment detail page.
  - *(Note: Above dynamic routes live inside `app/(teacher)/` folder).*
- **State Management & Mock Data**: 
  - Entire application state is managed by `DataProvider.tsx` via `DataContext`.
  - It loads hardcoded JSON from `mock/dashboard.json` and `mock/classes.json`.
  - Mock assessments are initialized directly in `DataProvider.tsx` (e.g., "Mid Term Examination", "Module 1 Quiz").
  - CRUD operations (addCourse, updateCourse, deleteCourse, etc.) update React local state but do not persist to a database or make HTTP calls.
- **API Setup**: 
  - The `services/` folder exists but only contains a `README.md`.
  - There are no `fetch` or `axios` instances configured. No `.env` files are present in the frontend directory.
- **Key Components**:
  - `StatsGrid`, `CourseGrid`, `SearchBar`, `EmptyState` (in `components/dashboard`).
  - Modals like `CourseModal` and `DeleteConfirmationModal`.
  - `Breadcrumbs`, `PageHeader`, `Button` (in `components/shared`).

## 5. Backend Deep Dive
- **Routes / Endpoints**:
  - `GET /health/db`: DB connectivity check.
  - `POST /extract`: Accepts `cp_file`, `qp_file`, `marks_file` and returns extracted parsed data using AI/parsing modules.
  - `POST /attainment`: Computes CO attainment from uploaded files and generates an Excel report.
  - `GET /attainment/report`: Downloads the generated `Attainment_Report.xlsx`.
  - `CRUD endpoints under /api/v1/`:
    - `/courses`: Managed via `routes/courses.py`
    - `/classes`: Managed via `routes/classes.py`
    - `/course_policies`: Managed via `routes/course_policies.py`
    - `/assessments`: Managed via `routes/assessments.py`
    - `/questions`: Managed via `routes/questions.py`
    - `/students`: Managed via `routes/students.py`
    - `/marks`: Managed via `routes/marks.py`
    - `/attainment`: Managed via `routes/attainment.py`
    - `/reports`: Managed via `routes/reports.py`
- **Models/Schemas**:
  - ORM Models include: `Course`, `Class`, `Student`, `Assessment`, `CoursePolicy`, `Document`, `Marks`, `Attainment`, `Report` (all extending a UUID base).
  - Pydantic Schemas match these models to handle request validation and response formatting.
- **Database & Auth**:
  - Connected via `config.py` fetching `DATABASE_URL` from `backend/.env`.
  - No authentication middleware, JWT, or session management is currently implemented in the API.
- **AI Integration**:
  - `main.py` explicitly looks for a local Ollama service (`http://127.0.0.1:11434/api/tags`) and attempts to spawn it via subprocess if unavailable.

## 6. Frontend <-> Backend Connection Status
- **Connection Status**: **No connection exists yet.** The frontend UI is entirely mocked via local React State. The backend is fully built and functioning independently but is not being consumed by the Next.js app.
- **CORS Config**: The backend `main.py` has CORS correctly configured to allow `http://localhost:3000` and `http://127.0.0.1:3000`.
- **Mismatches / Gaps**: 
  - The frontend relies on "slugs" (`course_slug`, `class_slug`) for identification in its mock data, whereas the backend strictly uses UUIDs (`id`) as primary keys for all entities. This will require a mapping or refactoring step to align frontend routing/state with the UUID-based backend.
  - The frontend has no environment variables pointing to the backend URL (e.g. `NEXT_PUBLIC_API_URL`).

## 7. Next Steps
1. **Full Codebase Audit**: A comprehensive [AUDIT.md](AUDIT.md) has been generated at the project root detailing all bugs, incomplete features, and dead code.
2. **Build Frontend API Client**: Create a shared fetch/axios wrapper to handle communication with the FastAPI backend.
3. **Wire Dashboard**: Connect the dashboard to the real `/api/v1/courses` endpoint as the first smoke test.
4. **Migrate Frontend Routing**: Update dynamic routes to use UUIDs instead of slugs to align with the backend database.
5. **Replace Mock CRUD**: Replace all `DataProvider.tsx` mock actions with real API calls across the application.
6. **End-to-End Manual Test**: Test the complete flow from CP upload to report generation through the UI.
7. **Defer**: Authentication and deployment configurations will be handled after core data flow is verified.

## 8. How to Run Locally

### Run Frontend
```bash
cd frontend
npm install
npm run dev
# Starts on http://localhost:3000
```

### Run Backend
Ensure PostgreSQL and Ollama are installed and running on your system.
1. Navigate to the backend directory:
```bash
cd backend
```
2. Create a `.env` file in the `backend` folder and add the database connection string:
```env
DATABASE_URL="postgresql+psycopg://user:password@localhost:5432/dbname"
```
3. Install dependencies:
```bash
pip install -r requirements.txt
```
4. Run migrations to build the schema:
```bash
alembic upgrade head
```
5. Start the API server:
```bash
python main.py
# Or using uvicorn directly:
# uvicorn main:app --reload
# Starts on http://localhost:8000
```
