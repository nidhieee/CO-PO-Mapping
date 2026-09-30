# Students & Assessments

This module manages the evaluation entities: `Student` representations and `Assessment` configurations.

## Design & Architecture

Assessments belong strictly to a `Class` (not a `Course`), as different classes of the same course might have different evaluation structures. The `Assessment` model (`backend/models/assessment.py`) intentionally stores `type` as a free-form string rather than a Postgres Enum. This allows the system to easily adopt new assessment types (e.g., "Mini Project") without requiring complex database migrations. The frontend currently defines a fixed list of 8 types (Mid-Term, Quiz, etc.) in `AddAssessmentModal.tsx`, but the backend remains flexible.

The `Student` model (`backend/models/student.py`) is uniquely identified by `roll_number` within a specific `class_id`.

## Corrections & Bug Fixes

- **Implicit Student Creation**: Students are currently created implicitly during the Marks upload process (`marks_upload_service.py`), rather than via a dedicated student enrollment flow. The system upserts students based on `roll_number` matches when processing Excel rows.

## Open Questions / Deferred

- **Frontend/Backend Model Misalignment**: The frontend `Assessment` type expects fields like `totalMarks` and `questionCount`, whereas the backend provides `total_marks` and derives question counts via separate queries. A data mapping layer will be necessary when integrating the UI.
- **Delete Assessment Non-Functional**: The frontend `DeleteAssessmentModal.tsx` currently only mocks deletion. When wired up, the backend requires related `Questions`, `MarksUpload`, and `AttainmentCalculation` records to be deleted first due to `ON DELETE RESTRICT` constraints.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Implemented `assessments` and `students` tables via Alembic. |
| 2026-09-02 | Added strict relational constraints to prevent cascading deletes of critical academic records. |
| 2026-09-05 | Documented model misalignments between frontend interfaces and backend schemas. |
