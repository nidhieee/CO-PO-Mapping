# Courses and Classes

## 1. Purpose

This module manages the academic hierarchy — Courses (subject definitions) and Classes (specific offerings) — and the Course Policy workflow: uploading, extracting, versioning, and serving a CP for a class.

## 2. How it works now

### 2.1 Data model

The hierarchy is strictly `Course → Class`. A `Course` (e.g. "Database Management Systems") is a global entity with a unique `code` and `name`, plus `department` and `abbreviation`. A `Class` represents one offering of a course in a specific `academic_year` and `division` (e.g. "TE-COMP-A 2025–26").

Both use UUID primary keys (DEC-15). Frontend routes use UUIDs directly in the URL (DEC-03), so there are no slugs in the backend schema.

`Course.semester` does not exist in the backend model — semester is an attribute of a `Class`, not a `Course`. The old `frontend-architecture.md` included semester on the `Course` interface; that interface has since been corrected.

### 2.2 Course Policy upload and extraction

The CP upload is a `POST /api/v1/course-policies` multipart request. The route is in `backend/routes/course_policies.py`. The full extraction pipeline:

1. The uploaded PDF is read into memory (20 MB cap, DEC-07). PyMuPDF (`fitz`) and pdfplumber extract text and tables.
2. The `backend/modules/cp/cp_parser_ai.py` runs up to five sequential LLM calls (via `llm_client.py`): metadata, COs, POs (regex first, then LLM), CO→PO mapping, assessment scheme.
3. For the mapping, table cells are aligned by code; the LLM only converts notation (H/M/L → 1/2/3, DEC-06). The mapping legend is not read or checked (NEW-05).
4. Pydantic parses the result; a rule-based validator (`cp_validator.py`) checks it.
5. If validation passes, a new `CoursePolicy` row is inserted (every upload is a new row, DEC-09), then `CourseOutcome`, `ProgramOutcome`, `ProgramSpecificOutcome`, and `COPOMapping` rows. The CP is committed before any of the child rows in the same session — see `course_policy_service.py`.
6. Today the route is `async def` but calls blocking code, stalling the whole API for every user during extraction (B-16; fixed in T0.2).

**Today's class-creation flow (B-20):** `AddClassModal.tsx` calls `POST /api/v1/classes` to create the class, then immediately uploads the CP. If extraction fails after the class is created, the class exists in the DB but the frontend doesn't know about it, so retrying gives a 409 duplicate. There is no UI to upload a CP for an existing class. T0.8 separates these two actions.

**CP history:** because every upload creates a new row (DEC-09), multiple CP versions exist per class. `GET /api/v1/classes/{id}/course-policies` returns all of them ordered by `created_at DESC`. The most recent one is automatically used in the workspace (B-27) regardless of whether it's been reviewed.

### 2.3 Frontend state

`DataProvider.tsx` holds `courses: Record<UUID, Course>` and `classes: Record<UUID, Class>`. On mount it fetches all courses, then all classes in parallel (one request per course). The `addCourse`, `updateCourse`, `deleteCourse`, `addClass`, `updateClass`, `deleteClass`, and `addCoursePolicy` functions call the API and update local state.

`number_of_classes` is a computed field in `DataProvider.tsx` (`course.classes.length`) — it doesn't map to any database column.

### 2.5 Page titles, breadcrumbs, and student count display (QF-2)

- **Titles and breadcrumbs:** Course, class, and assessment workspace pages display real entity names (`course_name`, `class_name`, assessment `name`) fetched from the API. If data has not loaded or is unavailable, neutral fallback labels ("Course", "Class", "Assessment") are displayed. Raw UUIDs or slugified UUID fragments (e.g. `split('-')` strings) are never rendered.
- **Loading and error states:** Skeletons and loaders are shown while fetching. If the backend is unreachable or an API request fails, an error banner is displayed ("Could not load this class. Is the backend running?") with a Retry button, while breadcrumbs remain neutral. If the entity is not found (404), a clear "Class not found" message is shown without leaking UUIDs.
- **Student count in Class Info bar:** Shows a real count only if provided by the backend (distinct students with marks or roster records returned by `GET /api/v1/classes/{class_id}/students`). When no student records exist, the info bar displays `—` with the tooltip `"Available after marks are uploaded"`, replacing the previously displayed class capacity/strength number (e.g. 58).

### 2.6 Relevant API endpoints

| Method | Path | What it does |
|---|---|---|
| `GET /api/v1/courses` | — | List all courses |
| `POST /api/v1/courses` | — | Create a course |
| `GET /api/v1/courses/{id}` | — | Get one course |
| `PATCH /api/v1/courses/{id}` | — | Update a course (PATCH ignores null today — B-22) |
| `DELETE /api/v1/courses/{id}` | — | Delete if no classes reference it |
| `GET /api/v1/classes` | — | List all classes |
| `POST /api/v1/classes` | — | Create a class |
| `GET /api/v1/classes/{id}` | — | Get one class |
| `PATCH /api/v1/classes/{id}` | — | Update a class |
| `DELETE /api/v1/classes/{id}` | — | Delete if no assessments reference it |
| `GET /api/v1/classes/{id}/students` | — | List roster / marks students for a class |
| `GET /api/v1/classes/{id}/course-policies` | — | List all CPs for a class |
| `POST /api/v1/course-policies` | — | Upload and extract a new CP |
| `GET /api/v1/course-policies/{id}` | — | Get one CP with its outcomes and mappings |

## 3. Known issues

- **B-16** — CP upload blocks the whole API event loop. → [PLAN.md T0.2](PLAN.md)
- **B-17** — Any exception during extraction is disguised as a 502 "extraction failed". → [PLAN.md T0.3](PLAN.md)
- **B-19** — API won't start unless Ollama is running. → [PLAN.md T0.2](PLAN.md)
- **B-20** — Class creation and CP upload are coupled; extraction failure leaves an orphan class. → [PLAN.md T0.8](PLAN.md)
- **B-21** — Once a CP has associated data, it cannot be deleted. → [PLAN.md T0.8](PLAN.md)
- **B-24** — Scanned/encrypted PDFs silently produce empty text; the LLM is still called. → [PLAN.md T2.6](PLAN.md)
- **B-25** — Duplicate CO or PO codes from the LLM cause an unhandled 502. → [PLAN.md T2.6](PLAN.md)
- **B-27** — The most recent CP is used automatically even if it hasn't been reviewed. → [PLAN.md T0.7](PLAN.md)
- **NEW-04** — One CO→PO mapping cell missing for the MPMC CP. → [PLAN.md QF-5](PLAN.md)
- **NEW-05** — Mapping legend "1=High, 3=Low" not read; stored values have inverted meaning. → [PLAN.md QF-5](PLAN.md)
- **NEW-06** — CP extraction takes ~7.5 min (5 sequential LLM calls). → [PLAN.md QF-4](PLAN.md)
- **NEW-07** — PO regex misses "2.2.1 PO-1:" numbering pattern. → [PLAN.md QF-4](PLAN.md)
- **UX-01** — No warning to the user that class creation takes minutes. → [PLAN.md QF-3](PLAN.md)

## 4. Open questions

- [D-9](shared_decisions.md) — One CP per course+year shared by all divisions, or per class as today?
- [D-13](shared_decisions.md) — Local-only Ollama, or may CP text go to a hosted model?
- [D-16](shared_decisions.md) — OK to delete the legacy `/extract` route?
- [D-18](shared_decisions.md) — Is the MPMC "1=High, 3=Low" mapping scale intentional?

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Created core `courses` and `classes` tables via Alembic (`43657157521f`). Initial CP parsing pipeline defined with `cp_parser_ai.py`. | courses-classes.md, course-policy-parsing.md |
| 2026-09-02 | Added cross-table ownership integrity constraints (`7edff4725479`). | courses-classes.md |
| 2026-09-05 | Documented module boundaries; identified slug-vs-UUID routing gap; identified CO-PO mapping strength type crash in `course_policy_service.py` (`int("H")` — subsequently fixed). | courses-classes.md, course-policy-parsing.md |
| 2026-09-09 | Documented strength normalization fix (H/M/L → 1/2/3); upload size limit added. | manav_work.md |
| 2026-09-10 | Frontend routing migrated from slugs to UUIDs (DEC-03). Class creation wired to real API. | manav_work.md |
| 2026-09-30 | Full audit of CP extraction pipeline: blocking event loop (B-16), 409 on retry (B-20), silent delete impossibility (B-21), scanned PDF fabrication risk (B-24), CP legend not read (NEW-05 discovered later on 2026-10-10). | Audit of 2026-09-30 (§3–4) |
| 2026-10-10 | Smoke test: class + CP upload confirmed working; NEW-04, NEW-05, NEW-06, NEW-07 logged. | PLAN.md H-2 |
| 2026-10-11 | QF-2: Removed UUID display in titles/breadcrumbs; added error/retry states for offline backend; student count fetches real count from `/classes/{id}/students` and shows "—" with tooltip when empty instead of hardcoded numbers; added separate "Class Strength" item to ClassInfo showing `currentClass.student_strength` (or "—" if empty) next to "Total Students". | PLAN.md QF-2 |
| 2026-10-11 | QF-2 regression fix: removed route param slug formatting fallback (`.split('-')`) in `[classSlug]/page.tsx` and `[assessmentSlug]/page.tsx`. Ensured class title and breadcrumbs display real class name (`class_name`), or "Division &lt;division&gt; · Semester &lt;semester&gt;", falling back to neutral "Class" when unloaded. | PLAN.md QF-2 |
