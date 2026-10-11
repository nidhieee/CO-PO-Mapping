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

Deleting an assessment from the frontend is currently impossible if it has questions, marks, or calculations due to `ON DELETE RESTRICT` constraints (B-21).

### 2.3 Question Paper Parsing

The upload route is `POST /api/v1/questions` (in `backend/routes/questions.py`).

1. The uploaded PDF is parsed via PyMuPDF/pdfplumber.
2. The AI parser (`backend/modules/qp/qp_parser_ai.py`) prompts Ollama for a JSON array of questions: ID, description, max marks, and an array of mapped CO tags.
3. The system maps a single question to multiple COs via the `QuestionCOMapping` join table.
4. Each extracted question is flushed to the database individually in a loop (`question_service.py`). A failure halfway through leaves partial extraction saves.
5. `parent_question_id` exists in the schema to handle nested questions (e.g., Q1a, Q1b), but the AI logic does not reliably detect hierarchy, so the service explicitly sets it to `None` for all questions (B-28).

**Duplicate question sets (B-03):** Every QP upload *adds* a new question set rather than replacing the old one. The workspace re-uploads the QP on every retry. Which set's CO tags are used is undefined.

### 2.4 Marks Processing

The entry point is `POST /api/v1/marks-uploads` (`backend/routes/marks.py`), delegating to `backend/services/marks_upload_service.py` and `backend/modules/marks/marks_service.py`. It uses `pandas` and `openpyxl`.

The core job is to map columns in the Excel sheet (representing questions) to the `Question` records already residing in the database for the assessment, then upsert students and insert `StudentMark` rows.

**Current heuristics and validations (updated in T0.5):**
- Sub-part header rows are only identified if the student identifier cell is empty AND >= 50% of question columns contain sub-part labels (`a–h`, `i–v`). Students named "A" or Div columns with "A"/"B" are not misidentified as headers (B-01).
- Rows without a student ID and without marks are skipped and reported (`Row X skipped: no student ID`). "Max Marks" rows are detected, excluded from students, and checked against question `max_marks` (B-02). Only rows with marks but no student ID are rejected.
- A single canonical `normalize_question_id` function is shared by QP, marks, and attainment calculation. IDs such as `1(a)`, `Q.1(a)`, `q1 (a)`, `1a` match seamlessly, and numeric headers without "Q" are recognized (B-05).
- Whole-question columns (e.g. "Q1" when paper defines "Q1(a)" and "Q1(b)") are saved as parent questions, and attainment calculation falls back to using the parent question marks when subquestion marks are not present (B-06).
- Every mark is validated against `0 <= mark <= question.max_marks`. Out-of-range marks are rejected with cell references (e.g., `D12: 99 is above max 10 for Q2(a)`), collecting all errors before failing (B-09).
- Blank name cells are sanitized so students are never saved with name `"nan"` (B-10).
- "AB" (absent) students are implicitly excluded from calculations (B-12).

## 3. Known issues

- **B-01** — Marks: rows with a single letter/numeral read as headers; students disappear. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-02** — Marks: any row without a student ID rejects the whole upload. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-03** — Every QP upload adds a new question set; old ones never removed. → [PLAN.md T0.4](PLAN.md)
- **B-05** — Question IDs don't match between QP and marks (e.g. "1(a)" vs "Q1(a)"). → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-06** — Whole-question total columns are thrown away at upload. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-09** — Marks outside 0 to max are accepted. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-10** — Blank name cells become "nan" under Pandas 3.0. → [PLAN.md T0.5](PLAN.md) (DONE)
- **B-21** — Assessment deletion blocked by RESTRICT constraints. → [PLAN.md T0.8](PLAN.md)
- **B-26** — Workspace results lost on refresh; QP/marks validation results never shown. → [PLAN.md T0.7](PLAN.md)
- **B-28** — `parent_question_id` is never used. → [PLAN.md T0.11](PLAN.md)
- **NEW-01** — Creating an assessment doesn't save to DB (regression). → [PLAN.md QF-1](PLAN.md)
- **NEW-03** — Class page shows fake student count. → [PLAN.md QF-2](PLAN.md)
- Silent parsing failures in marks upload (swallowed exceptions). → [PLAN.md T0.3](PLAN.md)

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
