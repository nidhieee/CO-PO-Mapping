# Database Schema

This document outlines the relational database schema implemented in PostgreSQL (Supabase) via SQLAlchemy and Alembic.

## Design & Architecture

The system uses UUIDs as primary keys across all tables to prevent ID enumeration and ease distributed generation. All tables extend a base mixin that provides `id`, `created_at`, and `updated_at` timestamps.

### Core Tables
1. **courses**: Global subjects (`code`, `name`, `department`).
2. **classes**: Specific instances of a course in an `academic_year`.
3. **students**: Identified by `roll_number`, tied to a `class_id`.
4. **assessments**: Evaluation events tied to a `class_id` (e.g., "Mid-Term").
5. **questions**: Individual questions within an assessment.

### Relational Mapping Tables
1. **course_policies**: Tracks CP documents uploaded for a `class_id`.
2. **course_outcomes**, **program_outcomes**, **program_specific_outcomes**: Hierarchical outcomes extracted from CP.
3. **co_po_mappings**: The strength relationships between COs and POs/PSOs.
4. **question_co_mappings**: Many-to-many join table linking a `question_id` to multiple `co_id`s.

### Assessment Processing
1. **marks_uploads**: Tracks Excel sheet uploads.
2. **student_marks**: Individual student scores per `question_id`.
3. **attainment_calculations**: Logs when the algorithm was run.
4. **question_attainments** / **co_attainments**: The calculated mathematical results.
5. **reports**: Tracks the generated Excel report files.

## Corrections & Bug Fixes

- **Orphaned Documents**: The `documents` table has `class_id` as a nullable foreign key. Report documents are currently created with `class_id = None`, meaning they float unattributed and would survive class deletion as orphaned rows.

## Open Questions / Deferred

- **Frontend Data Mapping**: The frontend `Course` and `Assessment` TypeScript interfaces share almost zero field names with the SQLAlchemy models (e.g., frontend expects `totalMarks`, backend provides `total_marks`). A robust DTO (Data Transfer Object) mapping layer will be required in the backend schemas to service the frontend client.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Initial models defined in `backend/models/`. |
| 2026-09-02 | Alembic migrations created and relational integrity constraints enforced. |
| 2026-09-05 | Documented the schema and highlighted DTO mapping needs. |
