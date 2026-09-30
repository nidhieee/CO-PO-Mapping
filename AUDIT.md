# AttainX — Full Code Audit

> **Read-only investigation. No files modified. Every issue references exact file + line/function.**
> Audit date: 2026-09-05 | Covers all backend/ and frontend/ files.

---

## 1. Broken / Non-Functional Code

### 1.1 Hardcoded Supabase credentials committed in `.env`
**File:** `backend/.env` — Line 1
The file contains a live Supabase database URL including username and plaintext password (`Cp@AttainX123`). This file is NOT excluded from version control — any `git push` exposes the credentials publicly.
**Severity: Critical** — Live database credentials in a committed file is an immediate security breach.

---

### 1.2 `calculate_question_attainment` — division by zero if `max_marks` is 0
**File:** `backend/modules/marks/marks_service.py` — Lines 185–215
`avg_marks / info["max_marks"]` has no zero-division guard. The function is never called anywhere but is dangerous if ever invoked.
**Severity: Medium** — Dead code today but crashes on any question with zero max marks.

---

### 1.3 `int(strength)` crashes when LLM returns `"H"`, `"M"`, `"L"` strength strings
**File:** `backend/services/course_policy_service.py` — Lines 136, 141
```python
strength=int(strength)   # crashes if strength is "H", "M", or "L"
```
The LLM returns CO-PO mapping strengths as letter strings (`"H"`, `"M"`, `"L"`). `int("H")` raises `ValueError` and crashes the entire CP upload request. The `report_generator.py` docstring and `_strength_fill()` function both confirm the LLM uses letter notation — the persistence layer directly contradicts this.
**Severity: High** — CP upload fails on every real academic document that uses H/M/L notation.

---

### 1.4 `DownloadSection.tsx` — Download button has no `onClick` handler
**File:** `frontend/components/assessment-workspace/DownloadSection.tsx` — Lines 18–24
The "Download Attainment Report" button renders correctly but clicking it does nothing — no `onClick`, no API call, no file download.
**Severity: High** — The primary output action of the system is non-functional.

---

### 1.5 `DeleteAssessmentModal.tsx` — Delete confirms but does not delete
**File:** `frontend/components/class-dashboard/DeleteAssessmentModal.tsx` — Lines 11–13
```typescript
const handleDelete = () => {
  // Mock delete
  onClose();
};
```
The `onDelete` callback from `AssessmentGrid` is never called. The assessment is not removed from state. The modal closes and nothing changes.
**Severity: High** — Core CRUD operation is silently non-functional.

---

### 1.6 `report_service.py` — disk write happens before DB commit, creating orphaned files on DB failure
**File:** `backend/services/report_service.py` — Lines 78–94
The `.xlsx` file is written to disk (line 80) before the DB transaction is committed (the caller in `routes/reports.py` commits after return). If any subsequent `db.flush()` fails, the file exists on disk but the DB row is rolled back — the state is permanently inconsistent.
**Severity: Medium** — Creates orphaned files or inconsistent state between DB and filesystem.

---

## 2. Incomplete Features (Half-Built)

### 2.1 Entire frontend disconnected from backend — mock data only
**File:** `frontend/components/providers/DataProvider.tsx` — Lines 4–5, 13–93
`DataProvider` imports exclusively from `@/mock/dashboard.json` and `@/mock/classes.json`. Assessment data is an 8-item hardcoded `initialMockAssessments` array (lines 13–86) embedded directly in the file. Zero `fetch()` or API calls exist anywhere in the frontend. All CRUD actions mutate in-memory React state only — nothing persists across page refreshes, and the backend is never contacted.
**What exists:** Full FastAPI backend, ORM layer, Alembic migrations, 10 route files.
**What's missing:** Any HTTP call from frontend to backend.
**Severity: Critical** — The core system integration does not exist.

---

### 2.2 `WorkspaceChartsSection.tsx` — always shows hardcoded attainment data
**File:** `frontend/components/assessment-workspace/WorkspaceChartsSection.tsx` — Lines 14–29
`coData` and `questionData` are module-level constants with hardcoded values. The function signature `WorkspaceChartsSection()` accepts no props and has no way to receive real data.
**What exists:** Chart rendering with Recharts.
**What's missing:** Props for real CO/question attainment, data source connection.
**Severity: High** — Charts always show the same fictional numbers regardless of the assessment.

---

### 2.3 `WorkspaceTablesSection.tsx` — always shows 5 hardcoded CO/question rows
**File:** `frontend/components/assessment-workspace/WorkspaceTablesSection.tsx` — Lines 44–55, 92–103
Both tables iterate `[1,2,3,4,5]` and compute display values with arithmetic on loop index (`65 + co * 3`, `70 + co * 2`). No props accepted.
**Severity: High** — Tables display fabricated numbers for every assessment.

---

### 2.4 `questions.parent_question_id` always NULL — hierarchy not persisted
**File:** `backend/services/question_service.py` — Lines 20–25
The docstring explicitly states this column is left unset because the QP pipeline doesn't expose parent links. Column exists in model and migration, always NULL.
**Severity: Low**

---

### 2.5 Old `/attainment` and `/extract` routes not connected to DB
**File:** `backend/main.py` — Lines 160–265
These legacy routes run the LLM pipeline and write a report to `output/Attainment_Report.xlsx` but never write to PostgreSQL. The new `/api/v1/` routes write to DB but have no frontend caller. The two systems are parallel and unconnected.
**Severity: High** — Creates ambiguity about which flow is authoritative; legacy flow silently overwrites reports.

---

### 2.6 `StatisticsSection.tsx` — `useEffect` and `useState` imported but never used
**File:** `frontend/components/assessment-workspace/StatisticsSection.tsx` — Line 3
Both hooks are imported for a planned number animation (commented on line 18) that was never implemented.
**Severity: Low**

---

### 2.7 `DownloadSection.tsx` — `enabled` prop accepted but button only has disabled state
**File:** `frontend/components/assessment-workspace/DownloadSection.tsx`
The `enabled` prop controls whether the button is disabled but there is no `onClick` action regardless of the `enabled` value.
**Severity: Medium**

---

## 3. Dead Code / Unused Code

### 3.1 `calculate_question_attainment` and `calculate_co_attainment` — never called anywhere
**File:** `backend/modules/marks/marks_service.py` — Lines 185–233
Neither function is imported or called in any other file. All attainment computation is done by `modules/attainment/attainment_service.py`. These are completely orphaned.

---

### 3.2 `useEffect`, `useState` imported but never used in `StatisticsSection.tsx`
**File:** `frontend/components/assessment-workspace/StatisticsSection.tsx` — Line 3
Dead imports for an unimplemented animation feature.

---

### 3.3 `student_count` computed in `DataProvider.tsx` but never exposed or consumed
**File:** `frontend/components/providers/DataProvider.tsx` — Line 164
Computed in `enrichedCourses` but absent from the `DataContextType` interface and from `types/dashboard.ts`. No component reads it.

---

### 3.4 `Input` component imported but not used in `AddAssessmentModal.tsx`
**File:** `frontend/components/class-dashboard/AddAssessmentModal.tsx` — Line 3
`import { Input } from "@/components/shared/Input"` — the modal uses raw `<input>` elements throughout.

---

### 3.5 `cp_ai_output.json` — leftover debug file at project root
**File:** `backend/cp_ai_output.json`
6423-byte LLM debug output from a test run. Not referenced by any code. Should be in `.gitignore` or deleted.

---

### 3.6 Legacy `GET /attainment/report` — superseded by `routes/reports.py`
**File:** `backend/main.py` — Lines 253–265
Serves a globally-shared, single-path file overwritten by every attainment run. The new `routes/reports.py` system generates per-report unique files. This legacy route is redundant and misleading.

---

## 4. Redundant / Duplicate Logic

### 4.1 Two parallel attainment computation entry points
**Files:**
- `backend/main.py` (`POST /attainment`) + `backend/modules/attainment/attainment_service.py`
- `backend/routes/attainment.py` + `backend/services/attainment_calc_service.py`

Both run the same algorithm with different data sources (freshly parsed vs persisted DB rows) and different outputs (file vs DB). No clear authoritative flow designated.

---

### 4.2 CO-PO strength as `int` in DB vs `"H"/"M"/"L"` strings in LLM output and report generator
**Files:** `backend/models/course_policy.py`, `backend/services/course_policy_service.py` lines 136/141, `backend/modules/report/report_generator.py` `_strength_fill()`
Three different strength representations with no conversion layer — this directly causes the crash in §1.3.

---

### 4.3 Duplicate `llm_client.py` — one per module
**Files:** `backend/modules/cp/llm_client.py`, `backend/modules/qp/llm_client.py`
Both files read identical env vars, define identical `OLLAMA_BASE_URL`/`MODEL_NAME` constants, and implement the same `generate_json()` function. Should be a single `backend/shared/llm_client.py`.

---

### 4.4 Assessment type — 8-value fixed list on frontend, unconstrained string in backend
**Files:** `frontend/components/class-dashboard/AddAssessmentModal.tsx` (8-item dropdown), `backend/models/assessment.py` (`type = Column(String, nullable=True)`)
Frontend enforces a fixed list; backend accepts any string. A backend-side enum or validator is missing.

---

## 5. Broken or Fragile Pipelines

### 5.1 Frontend → Backend: complete gap — no HTTP calls exist
**Flow:** User action → DataProvider state mutation → (nothing) → backend never reached
**Files:** `frontend/components/providers/DataProvider.tsx` all action functions (lines 196–293), all `backend/routes/` files
Every action updates React state only; no persistence across page refreshes; backend never contacted.

---

### 5.2 `marks_upload_service.py` imports a private function from `attainment_service`
**File:** `backend/services/marks_upload_service.py` — Line 40
```python
from modules.attainment.attainment_service import _normalize_question_id
```
Importing a private (underscore-prefixed) function across the module/service boundary. Any internal refactor of `attainment_service` silently breaks the marks persistence layer at import time.
**Severity: Medium**

---

### 5.3 `attainment_calc_service.py` imports 6 private functions from `attainment_service`
**File:** `backend/services/attainment_calc_service.py` — Lines 48–53
Six private functions imported across module boundary. Same fragility as §5.2.
**Severity: Medium**

---

### 5.4 `assessment_service.update_assessment` — cannot clear optional fields
**File:** `backend/services/assessment_service.py` — Lines 58–63
```python
if value is not None:
    setattr(assessment, key, value)
```
A PATCH with `{"date": null}` silently ignores the null — the field cannot be cleared.
**Severity: Low**

---

### 5.5 `question_service` — no rollback on partial question persistence failure
**File:** `backend/services/question_service.py` — Lines 83–113
`db.flush()` is called per-question inside the loop. If question 5 of 10 fails, questions 1–4 are flushed into a dirty session state.
**Severity: Medium**

---

## 6. Security / Data Integrity Gaps

### 6.1 Live database password in committed `.env` file
**File:** `backend/.env` — Line 1
Full connection string including plaintext password `Cp@AttainX123`. File is in the project directory, likely version-controlled.
**Severity: Critical**

---

### 6.2 No authentication on any API route
**Files:** All `backend/routes/` files and `backend/main.py`
Zero auth middleware, zero JWT/session validation. Any anonymous HTTP client can create, read, update, or delete any course, class, assessment, or report.
**Severity: Critical**

---

### 6.3 No file size limit on upload endpoints
**Files:** `backend/routes/course_policies.py`, `backend/routes/questions.py`, `backend/routes/marks.py`, `backend/main.py`
All upload routes call `await file.read()` with no size limit — a 500MB file will be loaded into memory before any validation.
**Severity: High** — Trivial denial-of-service via large file upload.

---

### 6.4 `int(strength)` — no ValueError guard on LLM string values
**File:** `backend/services/course_policy_service.py` — Lines 136, 141
Covered in §1.3. Not just a crash — a malformed LLM response can make an entire class's CP data un-importable.
**Severity: High**

---

### 6.5 CORS `allow_credentials=True` with no auth is misleading
**File:** `backend/main.py` — Lines 138–144
The CORS credential flag implies protected endpoints. With zero auth, this is meaningless — any origin can reach the API directly without CORS.
**Severity: Low** — Mismatch between intent and reality.

---

## 7. Data Model / Schema Inconsistencies

### 7.1 Frontend `Assessment` type vs backend `Assessment` DB model — zero field names match
**Frontend** (`frontend/components/class-dashboard/AssessmentGrid.tsx` lines 9–18):
`id: string, name, type, totalMarks, coAttainment, questionCount, studentCount, lastUpdated`
**Backend** (`backend/models/assessment.py`):
`id: UUID, name, type, total_marks, date, status`

| Frontend | Backend |
|---|---|
| `totalMarks` | `total_marks` (different name, different type) |
| `coAttainment` | Not on Assessment — lives in COAttainment table |
| `studentCount` | Not on Assessment model |
| `lastUpdated` | `date` or `updated_at` — ambiguous |
| `status` | Missing from frontend entirely |

**Severity: High** — Connecting frontend to backend requires a complete data mapping transformation layer.

---

### 7.2 Frontend `Course` type vs backend `Course` DB model
**Frontend** (`frontend/types/dashboard.ts`): `course_slug, semester, number_of_classes, last_updated`
**Backend** (`backend/models/course.py`): No `slug` column — uses `code` as unique key; semester is on `Class`, not `Course`; `number_of_classes` is computed, not stored; `last_updated` is `updated_at`.
**Severity: High**

---

### 7.3 Frontend `ClassEntry` type — `branch` and `class_slug` fields don't exist in DB model
**Frontend** (`frontend/types/classes.ts`): Has `class_slug`, `branch`, `student_strength`
**Backend** (`backend/models/course.py` `Class` table): No `slug`, no `branch` column; `student_strength` is `student_count` in DB.
**Severity: High**

---

### 7.4 CO-PO mapping strength representation — three incompatible formats
**LLM output:** `"H"`, `"M"`, `"L"` strings
**DB column:** `Integer` (from migration)
**Report generator:** `"H"`, `"M"`, `"L"` strings passed to `_strength_fill()`
No canonical conversion layer — this is the root cause of §1.3.
**Severity: High**

---

## 8. Configuration & Environment Issues

### 8.1 `OLLAMA_MODELS` hardcoded to machine-specific Windows path in `.env`
**File:** `backend/.env` — Line 10
```
OLLAMA_MODELS="D:\OllamaModels"
```
Machine-specific absolute path. Any other developer or deployment environment will have this pointing to a non-existent directory.
**Severity: Medium**

---

### 8.2 `num_ctx: 16384` hardcoded in LLM client
**File:** `backend/modules/cp/llm_client.py` — Line 56
Context window size should be an environment variable so it can be tuned for different hardware.
**Severity: Low**

---

### 8.3 `OUTPUT_DIR` uses a relative path
**Files:** `backend/main.py` line 32, `backend/services/report_service.py` line 29
Relative paths are resolved from the working directory of the process — fragile if the server is started from a directory other than `backend/`.
**Severity: Low**

---

### 8.4 Missing `DATABASE_URL` crashes the process at import time with no clear error
**File:** `backend/database.py` — Line 12
`create_engine(get_database_url())` is module-level; if `DATABASE_URL` is unset, the entire application crashes before FastAPI starts with only a `RuntimeError` stack trace — no helpful setup instructions.
**Severity: Medium**

---

## 9. Error Handling & Resilience Gaps

### 9.1 LLM call — no retry on timeout or transient Ollama failure
**File:** `backend/modules/cp/llm_client.py` — Lines 66–75
The `requests.post()` has a 300s timeout but zero retry logic. A single Ollama timeout (possible on 4GB GPU with 16K context) fails the entire upload permanently.
**Severity: Medium**

---

### 9.2 `marks_service.py` — per-sheet `except` returns `status: "success"` even on total failure
**File:** `backend/modules/marks/marks_service.py` — Lines 160–174
```python
except Exception as sheet_error:
    output[sheet_name] = {"questions": [], "error": str(sheet_error)}
```
The outer return (line 167) always says `"status": "success"`. If every sheet fails parsing, the caller sees "success" with empty question lists — the failure is silently buried.
**Severity: Medium**

---

### 9.3 `report_service.py` — no error handling around disk write
**File:** `backend/services/report_service.py` — Lines 78–81
```python
with open(path, "wb") as f:
    f.write(report_bytes)
```
No try/except. Disk-full or permission errors crash with an unhandled `OSError` after the DB rows are already flushed.
**Severity: Medium**

---

### 9.4 No error boundary components anywhere in the frontend
**Files:** All frontend page components
Currently data is synchronous (mock). When real async fetching begins, there are zero `try/catch`, zero error boundary components, and zero loading-state patterns — all pages will break simultaneously when the mock is replaced.
**Severity: High** — Structural gap requiring significant rework before API integration.

---

### 9.5 `ensure_ollama_running()` startup failure gives a minimal error message
**File:** `backend/main.py` — Lines 127–129
`RuntimeError: "Ollama did not become ready within the timeout"` gives no guidance on running `ollama pull qwen2.5:7b` or checking the `OLLAMA_MODELS` path.
**Severity: Low**

---

## 10. Frontend-Specific Issues

### 10.1 `WorkspaceChartsSection` — no props, always shows same hardcoded data
**File:** `frontend/components/assessment-workspace/WorkspaceChartsSection.tsx` — Line 31
Zero-argument component with hardcoded constants — see §2.2.

---

### 10.2 `WorkspaceTablesSection` — no props, iterates hardcoded `[1,2,3,4,5]`
**File:** `frontend/components/assessment-workspace/WorkspaceTablesSection.tsx` — Lines 44, 92
See §2.3.

---

### 10.3 `AddAssessmentModal.tsx` — `onAdd` prop typed as `any`
**File:** `frontend/components/class-dashboard/AddAssessmentModal.tsx` — Line 13
```typescript
onAdd: (assessment: any) => void;
```
Should be `(assessment: Assessment) => void`. The `any` typing bypasses TypeScript checking on the most critical data flow in the modal.

---

### 10.4 Modal state not reset when user closes without submitting
**File:** `frontend/components/class-dashboard/AddAssessmentModal.tsx`
`name`, `marks`, `assessmentType`, `assessmentDate` state values are reset only after successful submit (lines 69–73). If the user cancels halfway through, reopening the modal shows their previous partial input.

---

### 10.5 No loading/skeleton states anywhere in the component tree
**Files:** All frontend page and component files
All data is currently synchronous. No `Suspense`, no skeleton screens, no loading spinners. API integration will break every page with a blank flash on load.

---

### 10.6 `Input` component imported but unused in `AddAssessmentModal.tsx`
**File:** `frontend/components/class-dashboard/AddAssessmentModal.tsx` — Line 3
Dead import — see §3.4.

---

## 11. Backend-Specific Issues

### 11.1 `list_assessments_for_class` — no eager loading, potential N+1
**File:** `backend/services/assessment_service.py` — Lines 47–55
Related collections (`questions`, `marks_uploads`, etc.) are not eagerly loaded. Safe today since `AssessmentRead` doesn't include them, but fragile if the schema is extended.
**Severity: Low**

---

### 11.2 `list_calculations_for_assessment` — no `selectinload` for sub-results
**File:** `backend/services/attainment_calc_service.py` — Lines 190–198
Returns `AttainmentCalculation` without eagerly loading `question_attainments` or `co_attainments`. If these are ever returned in the list response, N+1 queries will fire.
**Severity: Low**

---

### 11.3 `count_students_for_upload` — loads all IDs to Python memory to count them
**File:** `backend/services/marks_upload_service.py` — Lines 183–189
```python
return len(list(db.scalars(...)))
```
Should use `SELECT COUNT(DISTINCT student_id)` at DB level instead of fetching all IDs into Python.
**Severity: Low**

---

### 11.4 `routes/reports.py` imports service function directly and reads ORM attribute
**File:** `backend/routes/reports.py` — Lines 19, 41
The route bypasses the standard route→service pattern by importing `get_course_policy` directly and accessing `.raw_extraction` on the ORM object, which may trigger an implicit lazy-load query outside the session boundary.
**Severity: Low**

---

### 11.5 No `slug`-to-UUID lookup endpoint — frontend uses slug-based routing
**Files:** `backend/routes/` — no slug lookup endpoint; `backend/models/course.py` — no slug column
The frontend uses `course_slug` and `class_slug` as URL path segments. The backend uses UUIDs as primary keys. When the frontend is connected, there is no endpoint to convert slug → UUID and no slug column in the DB.
**Severity: Medium** — Requires endpoint redesign before frontend can be connected.

---

### 11.6 `Document.class_id` nullable — report documents are unattributed rows
**File:** `backend/services/report_service.py` — Line 84
Report `Document` rows are created with `class_id=None`. If a class is deleted, its associated report documents survive as orphaned rows with no class association.
**Severity: Low**

---

## 12. Summary Table

| Category | Issues Found | Critical | Notes |
|---|---|---|---|
| 1. Broken / Non-Functional Code | 6 | 1 | §1.3 crashes all real CP uploads; §1.4/1.5 make core UI non-functional |
| 2. Incomplete Features | 7 | 1 | §2.1 is the system's single largest gap |
| 3. Dead Code | 6 | 0 | §3.1 most dangerous if ever called |
| 4. Redundant Logic | 4 | 0 | Duplicate LLM clients and attainment pipelines create maintenance burden |
| 5. Broken Pipelines | 5 | 1 | Frontend→backend gap means zero real persistence |
| 6. Security / Integrity | 5 | 2 | Committed credentials + zero auth = complete exposure |
| 7. Schema Inconsistencies | 4 | 0 | Zero field names match between frontend types and backend models |
| 8. Config & Environment | 4 | 0 | Machine-specific path in .env blocks other developers immediately |
| 9. Error Handling | 5 | 0 | §9.2 silent success on total failure is most dangerous in production |
| 10. Frontend-Specific | 6 | 0 | Every analytics component shows hardcoded data |
| 11. Backend-Specific | 6 | 0 | Mostly inefficiencies and coupling issues |
| **TOTAL** | **58** | **5** | |

### Top 5 to fix first:
1. **§6.1 / §1.1** — Remove `backend/.env` from version control, rotate the Supabase password immediately.
2. **§6.2** — Add authentication middleware (at minimum an API key) to all `/api/v1/` routes.
3. **§1.3 / §6.4** — Fix `int(strength)` in `course_policy_service.py` — add `{"H": 3, "M": 2, "L": 1}` conversion before the DB insert.
4. **§2.1 / §5.1** — Begin frontend API integration — replace `DataProvider` mock imports with real `fetch` calls to `/api/v1/`.
5. **§1.4 / §1.5** — Wire the Download button with an actual API call and call `onDelete` in `DeleteAssessmentModal`.
