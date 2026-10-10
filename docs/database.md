# Database

## 1. Purpose

This document describes the current PostgreSQL schema: all tables, their columns, relationships, constraints, and the Alembic migration history. It does not describe planned changes — those live in [PLAN.md](PLAN.md) (T0.4, T1.2 and others).

## 2. How it works now

### 2.1 Design principles

All tables extend a base mixin providing `id` (UUID v4, client-generated), `created_at`, and `updated_at` timestamps. Using UUIDs (DEC-15) prevents ID enumeration and eases distributed generation. Schema changes go through Alembic migrations only (DEC-02).

Ownership is enforced at the database level via composite foreign keys, not just application code. The migration `7edff4725479` added the cross-table integrity constraints — its ordering matters because composite FKs must be added after both referenced tables exist.

### 2.2 Table reference

#### Core

| Table | Key columns | Notes |
|---|---|---|
| `courses` | `id` UUID PK, `code` TEXT UNIQUE, `name` TEXT, `department` TEXT, `abbreviation` TEXT | Global subjects; no year. |
| `classes` | `id` UUID PK, `course_id` FK→courses, `academic_year` TEXT, `division` TEXT | A specific offering of a course. |
| `students` | `id` UUID PK, `class_id` FK→classes, `roll_number` TEXT, `name` TEXT | `roll_number` is unique within a `class_id`. Created implicitly from marks uploads (see assessments.md). |
| `assessments` | `id` UUID PK, `class_id` FK→classes, `name` TEXT, `type` TEXT (free-form, DEC-14), `total_marks` INTEGER, `status` TEXT | Status accepts any string today (B-22). |
| `documents` | `id` UUID PK, `class_id` FK→classes NULLABLE, `name` TEXT, `storage_path` TEXT NULLABLE | `storage_path` is never set (linked to T1.4). Report documents have `class_id = NULL`, creating orphans. |

#### Course Policy and outcomes

| Table | Key columns | Notes |
|---|---|---|
| `course_policies` | `id` UUID PK, `class_id` FK→classes, `program` TEXT, `course_code` TEXT, `year` TEXT, `assessment_scheme` JSONB NULLABLE | Every upload creates a new row (DEC-09); no draft/approved states yet (T1.2). `assessment_scheme` is populated but unused. |
| `course_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT, `order` INTEGER | `class_id` is denormalized here (DEC-10). |
| `program_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT | |
| `program_specific_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT | |
| `co_po_mappings` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `co_id` FK→course_outcomes, `po_id` FK→program_outcomes NULLABLE, `pso_id` FK→program_specific_outcomes NULLABLE, `strength` INTEGER | Composite FKs enforce that CO and PO/PSO belong to the same class. Strength normalization: H→3, M→2, L→1 (DEC-06). |

#### Assessment processing

| Table | Key columns | Notes |
|---|---|---|
| `questions` | `id` UUID PK, `assessment_id` FK→assessments, `class_id` FK→classes (denormalized, DEC-10), `question_no` TEXT, `text` TEXT, `max_marks` NUMERIC, `section` TEXT, `parent_question_id` FK→questions NULLABLE, `choice_group` TEXT NULLABLE, `display_order` INTEGER | No UNIQUE constraint on `(assessment_id, question_no)` yet — that's T0.4. `parent_question_id` is never written. `choice_group` is never read in calculations (B-12). |
| `question_co_mappings` | `question_id` FK, `co_id` FK, composite PK | Enforces same-class ownership via composite FK. A question can map to multiple COs. |
| `marks_uploads` | `id` UUID PK, `assessment_id` FK, `upload_file_name` TEXT, `status` TEXT, `template_version` TEXT NULLABLE, `file_hash` TEXT NULLABLE | `template_version` and `file_hash` are never written. |
| `student_marks` | `id` UUID PK, `marks_upload_id` FK, `student_id` FK, `question_id` FK, `marks` NUMERIC NULLABLE | `marks` is nullable (DEC-11): NULL = not attempted, 0 = scored zero. |

#### Attainment

| Table | Key columns | Notes |
|---|---|---|
| `attainment_calculations` | `id` UUID PK, `assessment_id` FK, `threshold_pct` NUMERIC, `status` TEXT | Does not record which CP or QP version was used (T1.2). |
| `question_attainments` | `id` UUID PK, `calculation_id` FK, `question_id` FK, `attempted_count` INTEGER, `passed_count` INTEGER, `attainment_pct` NUMERIC | |
| `co_attainments` | `id` UUID PK, `calculation_id` FK, `co_id` FK, `attainment_pct` NUMERIC | No `level` or `target_met` columns yet (T4.2). |
| `reports` | `id` UUID PK, `assessment_id` FK, `calculation_id` FK, `file_path` TEXT NULLABLE | `file_path` is a relative local-disk path (B-15). No `kind`, `version` or `generated_by`. |

### 2.3 Foreign key constraints and ownership

The migration `7edff4725479` ("cross-table ownership integrity constraints") added composite foreign keys of the form `(class_id, co_id) → (class_id, id) ON course_outcomes`. This makes it structurally impossible for a question in Class A to be mapped to a CO from Class B, even at the database level.

RESTRICT is used on all child FK relationships. This is intentional for accreditation history but creates a UX problem: once any data exists, deletion is impossible without first deleting children in order (B-21). T0.8 will add delete endpoints and archiving.

### 2.4 Migrations history

| Migration ID | What it did |
|---|---|
| `43657157521f` | Initial models: courses, classes, students, assessments, questions |
| `7edff4725479` | Cross-table ownership integrity constraints (composite FKs); ordering of this migration matters |
| *(subsequent)* | Added course_policies, course_outcomes, program_outcomes, program_specific_outcomes, co_po_mappings, marks_uploads, student_marks, attainment_calculations, question_attainments, co_attainments, reports, documents |

The repo `.venv` is empty; migrations must be run after installing dependencies in a virtualenv. On Windows:
```powershell
cd backend
python -m alembic upgrade head
```

`alembic check` (drift check) is not yet run in CI (T0.10).

### 2.5 Planned schema changes

The following changes are planned but not yet implemented — see [PLAN.md](PLAN.md) for full subtasks:

- **T0.4:** `UNIQUE(assessment_id, question_no)` on `questions`; clean up duplicate question sets.
- **T1.2:** CP lifecycle columns on `course_policies`; a new `question_sets` table with `UNIQUE(question_set_id, question_no)`; `provenance` JSONB and `edited_by`/`edited_at` on extracted rows; `course_policy_id` and `question_set_id` pinned on `attainment_calculations`.
- **T1.1:** New `users` table; `class_members` or `courses.owner_id`.
- **T1.3:** New `jobs` table.
- **T1.5:** New `audit_log` (append-only, no UPDATE/DELETE grants).
- **T4.1:** New `attainment_configs` table.
- **T4.2:** `level` and `target_met` on `co_attainments`; `average_marks` on `question_attainments`; new `po_attainment` and `class_attainment_rollups` tables.
- **T0.8:** `archived_at` on `classes` and `assessments`.

## 3. Known issues

- **B-04** — Duplicate question sets may pair a question with a CO from a different policy, breaking FK and causing 500. → [PLAN.md T0.4](PLAN.md)
- **B-21** — RESTRICT FKs make deletion impossible once any data exists. → [PLAN.md T0.8](PLAN.md)
- **B-22** — `Assessment.status` accepts any string; no field-level validation. → [PLAN.md T0.3](PLAN.md)
- **B-28** — `parent_question_id` and `template_version` / `file_hash` columns are never written. → [PLAN.md T0.11, T1.2](PLAN.md)
- Orphaned `documents` rows when `class_id` is NULL (from report documents). → [PLAN.md T1.4](PLAN.md)
- `storage_path` on `documents` is never set. → [PLAN.md T1.4](PLAN.md)

## 4. Open questions

- [D-11](shared_decisions.md) — Is the SAP ID the student identifier? One record per class or global?
- [D-17](shared_decisions.md) — Is the current Supabase data real or test? (Affects T0.4 and T1.2 migrations.)

## 5. Implementation timeline

| Date | Changes | Source |
|---|---|---|
| 2026-08-28 | Initial models defined in `backend/models/`. | database-schema.md |
| 2026-09-02 | Alembic migrations created; composite FK relational integrity constraints enforced (`7edff4725479`). | database-schema.md, courses-classes.md |
| 2026-09-05 | Documented schema, highlighted DTO mapping needs, orphaned documents issue. | database-schema.md |
| 2026-09-30 | Full audit of the schema: RESTRICT FK implications, missing version/provenance columns, `storage_path` never set, duplicate question set problem. | Audit of 2026-09-30 (§2, §4) |
