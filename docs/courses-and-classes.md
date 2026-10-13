# Courses and Classes

## 1. Purpose

This module manages the academic hierarchy — Courses (subject definitions) and Classes (specific offerings) — and the Course Policy workflow: uploading, extracting, versioning, and serving a CP for a class.

## 2. How it works now

### 2.1 Data model

The hierarchy is strictly `Course → Class`. A `Course` (e.g. "Database Management Systems") is a global entity with a unique `code` and `name`, plus `department` and `abbreviation`. A `Class` represents one offering of a course in a specific `academic_year` and `division` (e.g. "TE-COMP-A 2025–26").

**Names (T0.15, DEC-33):** a course has a full name (`name`) and a required `abbreviation` (max 15 characters); a class has a full name (`class_name`) and a required `abbreviation`. Each also has `display_name` ('full' | 'abbreviation', default 'full'), which says which of the two the UI shows. The Create/Edit Course modal and the Add Class wizard step 1 / Edit Class form have "Full name", "Abbreviation" and a radio group "Show on cards: Full name / Abbreviation". Cards, page titles and breadcrumbs show the chosen name (`courseLabel()` / `classLabel()` in `frontend/lib/displayName.ts`), with the other one as a subtitle on cards and page headers and as a tooltip. Search on the dashboard and the course page matches both names. The typed-name delete confirmation asks for the name that is shown.

**No program on courses (T0.15):** `courses.program` was removed. A course has `code`, `name`, `abbreviation`, `display_name`, `department` and `credits`. The report's "Program Name" comes from the course policy's own program, else the course's department.

**Year of study (T0.15):** `classes.year_of_study` is derived from `semester` by `class_service.derive_year_of_study` on every create and whenever the semester is updated (1–2 → 1, 3–4 → 2, 5–6 → 3, 7–8 → 4; empty when the semester is not a number). It is not a form field and is ignored if a client sends it.

Both use UUID primary keys (DEC-15). Frontend routes use readable slugs (UX-04, DEC-34): each course, class and assessment has a `slug` column, and ids never appear in the URL — see setup-and-architecture.md §2.5.

`Course.semester` does not exist in the backend model — semester is an attribute of a `Class`, not a `Course`. The old `frontend-architecture.md` included semester on the `Course` interface; that interface has since been corrected.

### 2.2 Course Policy upload and extraction

The CP upload is a `POST /api/v1/classes/{id}/course-policy` multipart request (`backend/routes/course_policies.py`). Since T1.3 it only queues a background job and answers `202 {job_id}`; the worker runs the pipeline below and the page follows the job ([setup-and-architecture.md §2.9](setup-and-architecture.md)). The full extraction pipeline:

1. The uploaded PDF is read into memory (20 MB cap, DEC-07). PyMuPDF (`fitz`) and pdfplumber extract text and tables.
2. The `backend/modules/cp/cp_parser_ai.py` runs up to five sequential LLM calls (via `llm_client.py`): metadata, COs, POs (regex first, then LLM), CO→PO mapping, assessment scheme.
3. For the mapping, table cells are aligned by code; the LLM only converts notation (H/M/L → 1/2/3, DEC-06). The mapping legend is not read or checked (NEW-05).
4. Pydantic parses the result; a rule-based validator (`cp_validator.py`) checks it.
5. If validation passes, a new `CoursePolicy` row is inserted (every upload is a new row, DEC-09), then `CourseOutcome`, `ProgramOutcome`, `ProgramSpecificOutcome`, and `COPOMapping` rows. The CP is committed before any of the child rows in the same session — see `course_policy_service.py`.
6. Extraction runs in the worker process, one job at a time, so it no longer stalls the API (B-16, fixed by T1.3). A class can have one queued or running Course Policy job; a second upload meanwhile answers 409.

**Class-creation two-step wizard (T0.8, DEC-25):** `AddClassModal.tsx` provides a two-step setup wizard:
1. **Step 1 ("Class details"):** All input fields start empty with validation on required fields. Submitting creates the class in the database with `setup_status = 'draft'`.
2. **Step 2 ("Course policy"):** The teacher uploads the Course Policy PDF for that specific class. The upload queues a background job (T1.3); the progress screen lists the job's real steps (Reading PDF → Course details → Course outcomes → Program outcomes → CO-PO mapping → Assessment scheme → Saving) as done ✓ / running / pending, with the elapsed time and the notice "You can leave this page — extraction continues in the background." Closing the dialog or the tab is allowed: the class stays in the "Setup incomplete" list showing "Extracting…", and reopening it (or the page) shows the progress again.
3. **Activation & Error handling:** When the job succeeds, the backend has set `setup_status = 'active'` and the dialog lists the created assessment cards with "Open class"; if the dialog was closed, the class simply moves from "Setup incomplete" to the class list. When the job fails, its error is shown with "Retry" (same file, while the browser still has it), "Choose another file", or "Discard Draft" (which deletes the draft class); nothing was saved.

**Assessment cards from the scheme (T0.12, FEAT-01):** in the same transaction that saves the Course Policy (first upload or replace), one assessment is created per component of the extracted `assessment_scheme` (details in [assessments.md §2.2](assessments.md)). The upload response adds `created_assessments` and `assessment_warning`; the wizard's Step 2 and the "Replace course policy" dialog now end on a success screen that lists the created cards (or shows "No assessment scheme found in the course policy — add assessments manually") before the teacher opens the class. A replace wipes the old cards with the rest of the class data and recreates them from the new policy.

**Draft visibility:**
- List endpoints exclude `draft` classes by default via a shared query helper (`apply_class_filters`); `?include_drafts=true` includes them. There is no archived state any more (T0.14).
- On the course page, draft classes appear in a distinct "Setup incomplete" section with "Continue setup" (re-opens Step 2) and "Discard". Directly navigating to a draft class URL redirects immediately to its setup step.

**Course policy lifecycle & replacement (T0.13, DEC-27):**
- Every class has exactly one course policy. There is no course policy version history.
- Uploading a new Course Policy for a class that already has one becomes a "replace" operation:
  1. Full extraction of the new file runs FIRST. If extraction fails, nothing is changed and an error is returned.
  2. On success, in ONE atomic database transaction, all dependent data for the class is deleted: reports (DB rows + generated files in `REPORTS_DIR`), attainment calculations and results, marks uploads and student marks, students of the class, questions and question-CO mappings, assessments, the old course policy (COs, POs, PSOs, mappings, and document references); then the new course policy is saved. If any step fails, everything rolls back.
  3. `GET /api/v1/classes/{id}/course-policy/replace-impact` returns counts of all items that will be deleted.
- The class page's `CoursePolicyPanel` provides a "Replace course policy" action. Before file selection, a warning modal displays the exact deletion counts from `replace-impact` and requires typing the class name to confirm. Once confirmed, the upload queues a background job (T1.3) and the dialog shows its real steps and elapsed time; the dialog can be closed, in which case the panel shows "Extracting the new course policy — <step>" with "View progress" (also after reloading the page). When the job succeeds the class shows the new policy and the assessment cards created from it; if it fails, nothing was deleted.

**Cascading deletes (T0.14, DEC-32):**
- Hierarchy: Course → Class → (Course Policy, Assessments → Questions → Marks → Attainment → Reports). Deleting anything deletes everything under it in ONE transaction, including report files on disk. There is no archiving and no 409 "has data" refusal.
- `backend/services/cascade_delete.py` holds the three entry points. `delete_assessment_tree` removes the assessment's reports (rows, files, document rows), calculations and results, marks uploads, student marks, questions and question-CO mappings. `delete_class_tree` calls it for every assessment, then removes students, the course policy (COs, POs, PSOs, CO-PO mappings) and every document row of the class. `delete_course_tree` calls `delete_class_tree` for all classes of the course, drafts included. They reuse the T0.4 / T0.13 wipe helpers and only flush; the route commits, or rolls everything back on any error.
- `DELETE /api/v1/courses/{id}`, `/classes/{id}` and `/assessments/{id}` call them. `GET …/{id}/delete-impact` returns the counts that will be deleted (`classes`, `course_policies`, `assessments`, `students`, `questions`, `marks_uploads`, `student_marks`, `calculations`, `reports`).
- UI: every Delete (course, class, assessment, and discarding a draft from the course page) opens the shared `DeleteConfirmationModal`. It loads the delete-impact, shows "This deletes 2 classes, 5 assessments, 120 marks, …" and enables Delete only after the item's name is typed. On success the item is removed from the UI and the counts are refetched; on failure it stays and the error is shown.
- A delete that fails and rolls back may already have removed report files from disk; the rows survive and the file is regenerated on the next download.

**Counts come from the database (T0.14):** `CourseRead` carries `class_count`, `draft_class_count` and `student_count` (computed per request in `stats_service.py`; active classes only, students = sum of class strength), and `GET /api/v1/dashboard/stats` returns `total_courses`, `total_classes`, `total_students`, `total_assessments`. Course cards, the course page's Total Classes / Total Students and the dashboard read these; `DataProvider.tsx` refetches them after every create or delete and no longer derives any count from client state. Draft classes are not counted and are listed under "Setup incomplete".

**Verification (T1.2, DEC-37, DEC-39):** every Course Policy has a review status. A new or replaced policy is `DRAFT`, shown on the class page's Course Policy panel as a grey "Not verified" badge. The teacher who owns the course (or an admin) clicks **Mark as verified** (`POST /api/v1/course-policies/{id}/approve`): the status becomes `APPROVED` and the badge turns green — "Verified · <name>, <date>". **Reopen** (`…/reopen`) puts it back to DRAFT and clears the reviewer. Another teacher gets 404. Nothing is blocked on it yet: generating attainment with an unverified policy still works (gating is T2.4). The panel's "Active" and VALID / NEEDS_REVIEW badges are unchanged in meaning: the latter is the automatic validator's result, not a person's sign-off.

**Database errors (T1.2):** if the database cannot be reached while a Course Policy is uploading, the response is 503 "Database unavailable, please try again", not "extraction failed" (parsing.md §2.4).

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
| `DELETE /api/v1/courses/{id}` | — | Delete the course and everything under it (all classes, drafts included) |
| `GET /api/v1/classes` | — | List all classes |
| `POST /api/v1/classes` | — | Create a class |
| `GET /api/v1/classes/{id}` | — | Get one class |
| `PATCH /api/v1/classes/{id}` | — | Update a class |
| `DELETE /api/v1/classes/{id}` | — | Delete the class and everything under it |
| `GET /api/v1/courses/{id}/delete-impact`, `GET /api/v1/classes/{id}/delete-impact` | — | Counts of everything the delete will remove |
| `GET /api/v1/dashboard/stats` | — | Totals counted from the database (active classes only) |
| `GET /api/v1/classes/{id}/students` | — | List roster / marks students for a class |
| `GET /api/v1/classes/{id}/course-policies` | — | List all CPs for a class |
| `POST /api/v1/course-policies` | — | Upload and extract a new CP |
| `GET /api/v1/course-policies/{id}` | — | Get one CP with its outcomes and mappings |
| `POST /api/v1/course-policies/{id}/approve`, `POST /api/v1/course-policies/{id}/reopen` | — | Mark the CP as verified by the signed-in user / put it back to DRAFT (owner or admin; others 404) |
| `POST /api/v1/classes/{id}/assessments/from-course-policy` | — | Create the CP's assessment cards for an existing class (skips existing names) |

**History (T1.5, DEC-43):** every create, edit and delete of a course or class, every course policy upload and replace, and "Mark as verified" / "Reopen" writes one entry to the audit log in the same transaction — who, when, a summary such as "Replaced course policy — deleted 5 assessments, 120 student marks", and the changed fields or counts. The class page has a collapsible "History" panel (collapsed by default) that lists what happened in the class, its course policy and its assessments, newest first, 20 at a time. Entries are kept when the class or course is deleted; an admin can still read them through `GET /api/v1/audit`. Details: [setup-and-architecture.md §2.10](setup-and-architecture.md).

## 3. Known issues

- **B-16** — CP upload blocks the whole API event loop. → [PLAN.md T0.2](PLAN.md)
- **B-17** — Any exception during extraction is disguised as a 502 "extraction failed". → [PLAN.md T0.3](PLAN.md)
- **B-19** — API won't start unless Ollama is running. → [PLAN.md T0.2](PLAN.md)
- **B-20** — Class creation and CP upload are coupled; extraction failure leaves an orphan class. → [PLAN.md T0.8](PLAN.md)
- **B-21** — Once a CP has associated data, it cannot be deleted. → [PLAN.md T0.8](PLAN.md), replaced by cascading deletes in [T0.14](PLAN.md) (DONE)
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
| 2026-10-11 | T0.7: Replaced hardcoded class CO/PO charts with empty state until rollups exist (T4.5). Course policy status displayed and flagged with review warning banner if needed_review (B-27). Removed fake values. | PLAN.md T0.7 |
| 2026-10-11 | T0.8: Safe class, CP, and delete lifecycle (fixes B-20, B-21, UX-01, UX-02; absorbs QF-3): two-step AddClassModal wizard (draft status, sequential animated progress with elapsed timer and navigation guards, retry/discard); class activated upon successful CP extraction; direct URL visits redirect to setup; CoursePolicyPanel displays active policy and version history; DELETE endpoints for unused CPs, calculations, reports (409 on blockers); archive/unarchive for classes and assessments with typed confirmation; query filters hide drafts and archived rows by default. | PLAN.md T0.8 |
| 2026-10-11 | T0.8 follow-up: Add Class wizard UI polish: taller modal layout (max-h ~90vh, min-h ~600px desktop) with fixed header/footer and custom scrollbar body; full viewport backdrop with blur and page scroll lock; CustomSelect upward flipping, 240px max-height, and scroll-into-view; 90° close (×) hover/focus rotation; Next arrow sliding hover animation; "Save draft" action on Step 1; "Back" button on Step 2 with PATCH update of the same draft class; prefers-reduced-motion support. | AddClassModal.tsx |
| 2026-10-11 | T0.13: Atomic Course Policy replace and wipe class data (DEC-27): POST `/api/v1/classes/{id}/course-policy` extracts new PDF first, then in ONE transaction wipes reports (DB rows + files), calculations and results, marks uploads and student marks, students, questions and mappings, assessments, old CP + documents, then saves new CP. Added GET `/api/v1/classes/{id}/course-policy/replace-impact`; removed CP version history and delete-version endpoint; CoursePolicyPanel warning modal with counts and typed confirmation. | PLAN.md T0.13 |
| 2026-10-11 | T0.12 (FEAT-01): saving a Course Policy now also creates its assessment cards in the same transaction; upload response returns `created_assessments` / `assessment_warning`; Add Class wizard and Replace dialog show the created cards on success; `POST /classes/{id}/assessments/from-course-policy` added for existing classes. | PLAN.md T0.12 |
| 2026-10-11 | T0.14 (DEC-32): cascading deletes for course / class / assessment in one transaction via `services/cascade_delete.py`, with `delete-impact` endpoints and one shared typed-name confirm modal; archiving removed (endpoints, UI, `archived_at`); course and dashboard counts now come from the backend and are refetched after every create/delete. | PLAN.md T0.14 |
| 2026-10-11 | T0.15 (DEC-33): full name + required abbreviation + per-item display choice for courses and classes (forms, cards, titles, breadcrumbs, search); `courses.program` removed; `classes.year_of_study` derived from semester. Migration `a7d2e5b91c40` written, not yet applied. | PLAN.md T0.15 |
| 2026-10-12 | T1.2 + UX-07: Course Policy review status (DRAFT / APPROVED) with approve / reopen endpoints and a verification badge on the Course Policy panel; provenance stored on COs, POs, PSOs and mapping cells; database errors during CP upload return 503 with a database message; stats / info cards and brand colour moved to theme tokens. Migration `e7b3d9c1a4f2` written (not yet applied). | PLAN.md T1.2, UX-07 |
| 2026-10-12 | T1.3 (DEC-40): the Course Policy upload (class wizard step 2 and "Replace course policy") queues a background job; real step list and elapsed time, no "don't close this tab" guard, "Extracting…" on draft classes, re-attach on load. | PLAN.md T1.3 |
| 2026-10-13 | T1.5 (DEC-43): course and class create / update / delete, course policy upload / replace and verify / reopen are written to the append-only audit log; "History" panel on the class page. | PLAN.md T1.5 |
