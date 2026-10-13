# Assessments and Marks

## 1. Purpose

This module handles the evaluation entities: Students, Assessments, Question Papers (upload and extraction), and Marks (upload, parsing, and validation).

## 2. How it works now

### 2.1 Students

The `Student` model is uniquely identified by `roll_number` within a specific `class_id`. There is currently no UI or API to create, edit, or delete students directly (T3.1).

Instead, students are **created implicitly** during the Marks upload process (`marks_upload_service.py`). When processing the Excel rows, the system upserts students based on `roll_number` matches. The system assumes the Excel sheet's roll numbers are perfectly consistent across different assessments; a typo in a roll number spawns a duplicate student record.

### 2.2 Assessments

Assessments belong strictly to a `Class` (not a `Course`), as different classes of the same course might have different evaluation structures. The `Assessment` model intentionally stores `type` as a free-form string (DEC-14), allowing new types without DB migrations. The frontend defines a fixed list of 8 types (Mid-Term, Quiz, etc.) in `AddAssessmentModal.tsx`.

**Create/Edit/List flow:** The class dashboard (`page.tsx`) requests the list of assessments for its class UUID via `DataProvider.tsx`, which fetches from the backend and maintains a global state map. Creating or editing an assessment triggers `addAssessment` or `updateAssessment` in `DataProvider.tsx`. These functions make the API call and immediately update the global state upon success so the UI stays in sync without a manual refresh. Modals are responsible for preserving user input on failure and displaying backend API errors.

The frontend expects fields like `totalMarks` and `questionCount`, whereas the backend provides `total_marks` and derives question counts via separate queries. The new API client handles this mapping.

**Deleting an assessment (T0.14, DEC-32):** `DELETE /api/v1/assessments/{id}` deletes the assessment and everything under it in one transaction — questions and question-CO mappings, marks uploads, student marks, calculations and their results, reports (rows, files on disk and document rows). `GET /api/v1/assessments/{id}/delete-impact` returns the counts. The class page's Delete opens the shared confirm modal, which shows those counts and requires typing the assessment's name. Students of the class are not deleted (they belong to the class). There is no archive option any more.

**Assessments created from the Course Policy (T0.12, FEAT-01):** when a Course Policy is saved (first upload or replace), `assessment_service.create_assessments_from_course_policy` creates one assessment per component of the policy's `assessment_scheme`, in the same transaction as the CP save. The pure mapping lives in `backend/modules/cp/assessment_scheme.py`:
- **Name:** the scheme's component name. A numbered component ("Class test 1 and 2", or "Class Test" with rules like "Two tests … 10 marks each" that add up) becomes one card per test with the marks split. Rows that only total other components ("ICA", "Total", "Internal assessment") are skipped.
- **Type:** mapped by keyword to the allowed types. Class Test / Mid-Term → `Mid-Term`, Quiz → `Quiz`, TEE / end-term → `Final Exam` (question-paper types); Project → `Project`, Lab / Practical → `Practical`, Lab Exam / Viva → `Lab Exam`, Assignment → `Assignment`, Presentation / Case study → `Presentation`, Participation → `Class Participation`, Tutorial, Research (marks-only types). An unknown name gets the closest match (fallback `Mid-Term`) and a "Type guessed" note.
- **Marks:** `total_marks` is the raw maximum. If the scheme scales the component ("100 Marks (scaled down to 50)", "100 → 50"), the scaled value is kept separately and shown on the card. A bare percentage gives no marks (shown as a note).
- **Status / source:** status `CREATED`; the API returns `source = "course_policy"` (otherwise `"manual"`), plus `scaled_marks` and `source_note`. These three are read-only and are not columns on `assessments`: they are recorded on the policy in `course_policies.raw_extraction["auto_assessments"]`, keyed by assessment id, so no migration was needed.
- **Date (T0.15):** the cards are dated with the day the course policy's extraction finished (the policy's creation date, in the server's local time). Both the automatic creation on CP save and `POST …/assessments/from-course-policy` use that date; the teacher can change it like any other field. Manually added assessments keep whatever date the teacher enters.
- **Empty or unreadable scheme:** nothing is created and the response carries the warning "No assessment scheme found in the course policy — add assessments manually".
- **Existing classes:** `POST /api/v1/classes/{id}/assessments/from-course-policy` creates the cards for a class that has a CP, skipping names that already exist (case-insensitive), and returns `{created, skipped_existing, warning}`; 404 if the class has no CP.
- **UI:** CP-sourced cards look like any other card (the "From course policy" badge was removed in UX-07) and can be edited or deleted like any other. The class page shows "Create assessments from course policy" while an active class has no CP-sourced card. The type dropdowns list all eleven backend types; `Assignment` and `Lab Exam` use the marks-only workspace.

### 2.3 Question Paper Parsing

The upload route is `POST /api/v1/questions` (in `backend/routes/questions.py`).

1. The uploaded PDF is parsed via PyMuPDF/pdfplumber.
2. The AI parser (`backend/modules/qp/qp_parser_ai.py`) prompts Ollama for a JSON array of questions: ID, description, max marks, and an array of mapped CO tags.
3. The system maps a single question to multiple COs via the `QuestionCOMapping` join table.
4. Each extracted question is flushed to the database individually in a loop (`question_service.py`). A failure halfway through leaves partial extraction saves.
5. `parent_question_id` exists in the schema to handle nested questions (e.g., Q1a, Q1b), but the AI logic does not reliably detect hierarchy, so the service explicitly sets it to `None` for all questions (B-28).

**One question set per assessment (T0.4, fixes B-03, B-04):** An assessment has exactly one question set. A second plain upload returns 409 Conflict ("This assessment already has a question paper. Replace it instead."). Replacing (`POST .../questions?replace=true`) extracts and validates the new file first; on success, old questions, question-CO mappings, marks uploads, student marks, calculations, and reports are deleted, and new questions are saved in ONE transaction. `GET .../questions/replace-impact` returns counts. Enforced by `UNIQUE(assessment_id, question_no)`.

**Extraction is a background job (T1.3, DEC-40):** "Extract questions" and "Extract & Replace" upload the PDF to `POST /api/v1/assessments/{id}/questions`, which checks the request (including the 409 rules above and "Ollama is running"), queues a job and answers `202 {job_id}`. The Question Paper card (first upload) or the replace dialog then shows the job's real steps — Reading PDF → Questions → CO tags → Saving — and the elapsed time, with "You can leave this page — extraction continues in the background." Coming back to the assessment re-attaches to a job that is still going. When it succeeds the saved questions are loaded; when it fails the error is shown with Retry and nothing was saved or deleted. One queued or running Question Paper job per assessment (a second upload → 409). Details: [setup-and-architecture.md §2.9](setup-and-architecture.md).

**Workspace upload order (UX-03):** the workspace enforces Question Paper → Student Marks → Generate. Only the Question Paper card is active at first ("Extract questions"); the Student Marks card is locked ("Extract questions first") until questions are saved, then offers "Extract marks"; "Generate Attainment" appears only after marks are saved. A file that is selected but not yet extracted is labelled "Not extracted yet"; saved cards show the question / student count with "Replace". Marks-only assessment types have no Question Paper card, so their marks card is never locked.

**Verification (T1.2, DEC-37, DEC-39):** each assessment carries a review status for its question paper (`qp_review_status`, with `qp_reviewed_by` and `qp_reviewed_at`). Uploading or replacing the question paper sets it to `DRAFT`; so does deleting the questions. On the workspace's Question Paper card the saved questions show a grey "Not verified" badge and a **Mark as verified** button (`POST /api/v1/assessments/{id}/questions/approve`); once verified the badge is green — "Verified · <name>, <date>" — and the button becomes **Reopen** (`…/questions/reopen`). Approving an assessment that has no questions is a 409. Owner or admin only; another teacher gets 404. Generating attainment is not blocked by an unverified question paper yet (T2.4). Marks-only assessments have no question paper and so no badge.

Each saved question also stores a `provenance` record (method `llm`, with the question as first extracted); see parsing.md §2.6.

### 2.4 Marks Processing

The entry point is `POST /api/v1/marks-uploads` (`backend/routes/marks.py`), delegating to `backend/services/marks_upload_service.py` and `backend/modules/marks/marks_service.py`. It uses `pandas` and `openpyxl`.

The core job is to map columns in the Excel sheet (representing questions) to the `Question` records already residing in the database for the assessment, then upsert students and insert `StudentMark` rows.

**One marks upload per assessment (T0.4):** An assessment has exactly one marks upload. If one exists, a plain upload returns 409 Conflict ("This assessment already has a marks upload. Replace it instead."). Replacing (`POST .../marks-uploads?replace=true`) validates first; on success, old marks uploads, student marks, calculations, and reports are deleted (students enrolled in the class are kept), and new marks are saved in ONE transaction. `GET .../marks/replace-impact` returns counts.

**Current heuristics and validations (updated in T0.5):**
- Sub-part header rows are only identified if the student identifier cell is empty AND >= 50% of question columns contain sub-part labels (`a–h`, `i–v`). Students named "A" or Div columns with "A"/"B" are not misidentified as headers (B-01).
- Rows without a student ID and without marks are skipped and reported (`Row X skipped: no student ID`). "Max Marks" rows are detected, excluded from students, and checked against question `max_marks` (B-02). Only rows with marks but no student ID are rejected.
- A single canonical `normalize_question_id` function is shared by QP, marks, and attainment calculation. IDs such as `1(a)`, `Q.1(a)`, `q1 (a)`, `1a` match seamlessly, and numeric headers without "Q" are recognized (B-05).
- Whole-question columns (e.g. "Q1" when paper defines "Q1(a)" and "Q1(b)") are saved as parent questions, and attainment calculation falls back to using the parent question marks when subquestion marks are not present (B-06).
- Every mark is validated against `0 <= mark <= question.max_marks`. Out-of-range marks are rejected with cell references (e.g., `D12: 99 is above max 10 for Q2(a)`), collecting all errors before failing (B-09).
- Blank name cells are sanitized so students are never saved with name `"nan"` (B-10).
- "AB" (absent) students are implicitly excluded from calculations (B-12).

**History (T1.5, DEC-43):** creating, editing and deleting an assessment, extracting or replacing its question paper, uploading or replacing its marks, verifying or reopening the question paper, generating attainment and downloading the report each write one entry to the audit log in the same transaction. Marks entries hold only counts ("Uploaded marks — 62 students, 496 marks") and the upload's id: no mark and no student name or roll number is stored in the log. The assessment workspace ends with a collapsible "History" panel (collapsed by default) listing these entries newest first. Details: [setup-and-architecture.md §2.10](setup-and-architecture.md).

## 3. Known issues

- **B-01** — Marks: rows with a single letter/numeral read as headers; students disappear. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-02** — Marks: any row without a student ID rejects the whole upload. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-03** — Every QP upload adds a new question set; old ones never removed. → [PLAN.md T0.4](PLAN.md) (DONE)
- **B-05** — Question IDs don't match between QP and marks (e.g. "1(a)" vs "Q1(a)"). → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-06** — Whole-question total columns are thrown away at upload. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-09** — Marks outside 0 to max are accepted. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-10** — Blank name cells become "nan" under Pandas 3.0. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-21** — Assessment deletion blocked by RESTRICT constraints. → [PLAN.md T0.8](PLAN.md), replaced by cascading deletes in [T0.14](PLAN.md) (DONE)
- **B-26** — Workspace results lost on refresh; QP/marks validation results never shown. → [PLAN.md T0.7](PLAN.md)
- **B-28** — `parent_question_id` is never used. → [PLAN.md T0.11](PLAN.md)
- **NEW-01** — Creating an assessment doesn't save to DB (regression). → [PLAN.md QF-1](PLAN.md)
- **NEW-03** — Class page shows fake student count. → [PLAN.md QF-2](PLAN.md)
- Silent parsing failures in marks upload (swallowed exceptions). → [PLAN.md T0.3](PLAN.md)
- **NEW-08** — Marks import counts 79 students where the DM MT-1 sheet has 83; the extracted question count/IDs also did not match the QP (DM MT-1). → [PLAN.md §6 Marks & Attainment track](PLAN.md)

## 4. Open questions

- [D-6](shared_decisions.md) — Marks-only assessments (Project, Lab, Presentation): map to teacher-chosen COs or exclude?
- [D-8](shared_decisions.md) — Multi-set papers (Set A/B/C): model one set per paper, with a "Set" column in the marks template?
- [D-10](shared_decisions.md) — Correcting marks: in-app cell edits with a reason, or only by re-uploading?
- [D-11](shared_decisions.md) — Is the SAP ID the canonical identifier? One record per class or global?

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Implemented `assessments` and `students` tables. AI extraction pipeline built for QP. Initial Excel parser and marks persistence created. | students-assessments.md, question-paper-parsing.md, marks-processing.md |
| 2026-09-02 | Added strict relational constraints to prevent cascading deletes. | students-assessments.md |
| 2026-09-05 | Documented intentionally deactivated hierarchical question support, silent failure patterns in marks parser, implicit student creation. | students-assessments.md, question-paper-parsing.md, marks-processing.md |
| 2026-09-30 | Full audit identified heuristic bugs in marks extraction (B-01, B-02, B-05, B-09, B-10), the duplicate question set issue (B-03), transaction integrity gaps in QP save. | Audit of 2026-09-30 (§4, §5) |
| 2026-10-10 | Conflict-resolution regression prevented assessment creation (NEW-01). | PLAN.md H-2 |
| 2026-10-10 | Fixed assessment creation (NEW-01). A bad merge conflict had duplicated fields and replaced React state with `FormData`, omitting required fields like `type` and `date`. Restored state-based API calls. | PLAN.md QF-1 |
| 2026-10-11 | Removed unused "description" field from AddAssessmentModal, EditAssessmentModal, frontend types/services, and backend schemas (DEC-22). Database column kept intact without migration. | DEC-22 |
| 2026-10-11 | T0.5 (fixes B-01, B-02, B-05, B-06, B-09, B-10): Sub-part header detection requiring empty ID + >=50% labels; ID-less row skipping & reporting; Max Marks row detection & validation; shared question-ID normalizer across QP/marks/attainment; parent question total fallback in saved-data flow; range check [0, max] with cell references collecting all errors; empty student names never 'nan'. | PLAN.md T0.5 |
| 2026-10-11 | T0.7 (fixes B-26, B-27): Workspace loads saved questions and latest calculation on mount (survives refresh); removed mock Quiz mapping modal and file gate, displaying questions read-only; validation warnings panel surfaces QP and marks warnings; continue-anyway confirmation for untagged questions; student count from calculation/marks; no invented max marks fallback; course policy status and review banner displayed. | PLAN.md T0.7 |
| 2026-10-11 | T0.4 (fixes B-03, B-04; checks B-06): One question set and one marks upload per assessment; plain upload returns 409 Conflict if already present; ?replace=true validates first, then wipes dependent data in one transaction (QP replace wipes questions, marks, calculations, reports; marks replace wipes marks, calculations, reports, keeping students); replace-impact endpoints return deletion counts; UNIQUE(assessment_id, question_no) constraint added via migration e1f893d9a102; workspace UI never re-uploads QP on Generate, warning modal with typed confirmation for QP replace. | PLAN.md T0.4 |
| 2026-10-11 | UX-03: Add/Edit Assessment modals rebuilt on the shared `FormModal` (90vh cap, fixed header/footer, scrolling body); date picker and dropdowns portalled so they are never clipped; workspace upload flow enforced in order (Extract questions → Extract marks → Generate) with "Not extracted yet" vs saved states. | PLAN.md UX-03 |
| 2026-10-11 | T0.12 (FEAT-01): assessment cards auto-created from the CP's assessment scheme on CP save (same transaction) with type mapping, raw vs scaled marks, `source = "course_policy"`; warning when the scheme is empty; `POST /classes/{id}/assessments/from-course-policy` for existing classes; "From course policy" badge and class-page button. No migration. | PLAN.md T0.12 |
| 2026-10-11 | T0.14 (DEC-32): deleting an assessment cascades to its questions, marks, calculations and reports in one transaction; `delete-impact` endpoint and shared typed-name confirm modal; assessment archiving removed. | PLAN.md T0.14 |
| 2026-10-11 | T0.15 (DEC-33): assessments created from the course policy are dated with the extraction date; migration `a7d2e5b91c40` backfills existing CP-sourced assessments that have no date. | PLAN.md T0.15 |
| 2026-10-12 | T1.2 + UX-07: question-paper review status on assessments (DRAFT / APPROVED) with approve / reopen endpoints and a verification badge on the Question Paper card; provenance stored on questions; database errors during QP upload return 503 with a database message; "From course policy" badge removed from assessment cards. Migration `e7b3d9c1a4f2` written (not yet applied). | PLAN.md T1.2, UX-07 |
| 2026-10-12 | T1.3 (DEC-40): Question Paper extraction (first upload and replace) is a background job with a real step list, elapsed time and re-attach on load; one active job per assessment. | PLAN.md T1.3 |
| 2026-10-13 | T1.5 (DEC-43): assessment create / update / delete, question paper extract / replace / verify / reopen, marks upload / replace, attainment generation and report download are written to the append-only audit log (counts and ids only); "History" panel in the assessment workspace. | PLAN.md T1.5 |
