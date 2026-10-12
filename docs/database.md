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
| `users` | `id` UUID PK (= the Supabase auth user id, never generated here), `email` TEXT UNIQUE, `full_name` TEXT, `role` TEXT ('ADMIN' \| 'FACULTY', default 'FACULTY', CHECK), `created_at` TIMESTAMPTZ | One row per person who has signed in, created on their first authenticated request (T1.1). No password is stored; Supabase Auth owns credentials. |
| `courses` | `id` UUID PK, `owner_id` UUID FK→users (nullable, ON DELETE SET NULL), `code` TEXT (unique per owner), `name` TEXT (full name), `abbreviation` TEXT NOT NULL, `display_name` TEXT ('full' \| 'abbreviation', default 'full'), `department` TEXT, `credits` NUMERIC, `slug` TEXT NOT NULL | Subjects; no year. Each belongs to one teacher (`owner_id`, T1.1); a NULL owner means "not assigned yet" and only an ADMIN sees it. |
| `classes` | `id` UUID PK, `course_id` FK→courses, `academic_year` TEXT, `class_name` TEXT (full name), `abbreviation` TEXT NOT NULL, `display_name` TEXT ('full' \| 'abbreviation', default 'full'), `division` TEXT, `semester` TEXT, `year_of_study` INT (derived from semester), `setup_status` TEXT ('draft' \| 'active'), `slug` TEXT NOT NULL | A specific offering of a course. Draft offerings hidden until CP extracted (T0.8). |
| `students` | `id` UUID PK, `class_id` FK→classes, `roll_number` TEXT, `name` TEXT | `roll_number` is unique within a `class_id`. Created implicitly from marks uploads (see assessments.md). |
| `assessments` | `id` UUID PK, `class_id` FK→classes, `name` TEXT, `type` TEXT (free-form, DEC-14), `total_marks` INTEGER, `status` TEXT, `slug` TEXT NOT NULL | Archived rows hidden from default lists (T0.8). Status accepts any string today (B-22). |
| `documents` | `id` UUID PK, `class_id` FK→classes NULLABLE, `name` TEXT, `storage_path` TEXT NULLABLE | `storage_path` is never set (linked to T1.4). Report documents have `class_id = NULL`, creating orphans. |

#### Course Policy and outcomes

| Table | Key columns | Notes |
|---|---|---|
| `course_policies` | `id` UUID PK, `class_id` FK→classes, `program` TEXT, `course_code` TEXT, `year` TEXT, `assessment_scheme` JSONB NULLABLE | Exactly one active course policy per class (DEC-27); replacing it atomically deletes all dependent class data (assessments, questions, marks, calculations, reports) in one transaction (T0.13). No version history. |
| `course_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT, `order` INTEGER | `class_id` is denormalized here (DEC-10). |
| `program_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT | |
| `program_specific_outcomes` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `code` TEXT, `description` TEXT | |
| `co_po_mappings` | `id` UUID PK, `class_id` FK→classes, `course_policy_id` FK→course_policies, `co_id` FK→course_outcomes, `po_id` FK→program_outcomes NULLABLE, `pso_id` FK→program_specific_outcomes NULLABLE, `strength` INTEGER | Composite FKs enforce that CO and PO/PSO belong to the same class. Strength normalization: H→3, M→2, L→1 (DEC-06). |

#### Assessment processing

| Table | Key columns | Notes |
|---|---|---|
| `questions` | `id` UUID PK, `assessment_id` FK→assessments, `class_id` FK→classes (denormalized, DEC-10), `question_no` TEXT, `text` TEXT, `max_marks` NUMERIC, `section` TEXT, `parent_question_id` FK→questions NULLABLE, `choice_group` TEXT NULLABLE, `display_order` INTEGER | `UNIQUE(assessment_id, question_no)` enforced (T0.4, migration `e1f893d9a102`). Exactly one question set per assessment. `parent_question_id` is never written. `choice_group` is never read in calculations (B-12). |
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

**Cascading deletes are done in application code (T0.14, DEC-32):** the RESTRICT keys stay as they are; `backend/services/cascade_delete.py` deletes children before parents in one transaction (reports → calculations → marks uploads / student marks → questions → assessment; then students → course policy → documents → class; then the course). So deleting a course, class or assessment removes its whole tree, and nothing can be left orphaned by a partial delete. `classes.archived_at` and `assessments.archived_at` are no longer mapped by the models; migration `f3a9c4d7b215` removes them from the database.

**URL slugs (UX-04, DEC-34):** `courses.slug`, `classes.slug` and `assessments.slug` hold the readable URL segment: lowercase, hyphenated, built from the abbreviation (or the name when there is none; assessments use the name). Uniqueness is per parent — `UNIQUE (owner_id, slug)` on courses (per owner since T1.1), `UNIQUE (course_id, slug)` on classes, `UNIQUE (class_id, slug)` on assessments — and a clash gets "-2", "-3", …. They are assigned by a session `before_flush` hook in `backend/models/slugs.py`: every new row gets one, and a row whose abbreviation/name changed gets a fresh one (kept when the new text slugifies to the same thing). Course slugs avoid the frontend's top-level routes (`dashboard`, …). Slugs are resolved to rows only by `GET /courses/by-slug/{slug}` (among the caller's own courses), `GET /courses/{course_id}/classes/by-slug/{slug}` and `GET /classes/{class_id}/assessments/by-slug/{slug}`; all foreign keys and every other endpoint keep using UUIDs.

**Ownership (T1.1, DEC-36):** `courses.owner_id` → `users.id` is the only ownership column. Everything else belongs to a course through the existing chain (class → course policy / assessments → questions → marks → calculations → reports), so no other table needed a new column. `uq_courses_owner_code` and `uq_courses_owner_slug` replace the old global `uq_courses_code` and `uq_courses_slug`; `ix_courses_owner_id` indexes the owner. The rule itself (FACULTY: own courses only; ADMIN: all; otherwise 404) is enforced in `backend/services/access.py`, not by the database.

**Review status (T1.2):** `course_policies` has `review_status` (`'DRAFT'` | `'APPROVED'`, NOT NULL, default `'DRAFT'`, CHECK `ck_course_policies_review_status`), `reviewed_by` (FK → users, SET NULL) and `reviewed_at` (timestamptz). `assessments` has the same three for its question paper: `qp_review_status` (CHECK `ck_assessments_qp_review_status`), `qp_reviewed_by`, `qp_reviewed_at`. A replaced Course Policy is a new row, so it is DRAFT again; uploading, replacing or deleting an assessment's questions resets its three columns. This is separate from `course_policies.status` (`VALID` / `NEEDS_REVIEW`), which is the validator's result, not a person's sign-off.

**Provenance (T1.2):** `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, `co_po_mappings` and `questions` each have a nullable JSONB `provenance`: `{"method": "llm" | "regex" | "table" | "manual", "page": int | null, "source_text": str | null (at most 500 characters), "original_value": any}`. It is written when the row is saved and is never returned by the API or shown in the UI. Rows saved before T1.2 have `NULL`.

**Row Level Security (T1.1, S-10):** RLS is enabled on every table, `alembic_version` included, with no policies. The Supabase anon key (public, in the frontend) therefore reads and writes nothing through Supabase's REST API. The backend connects as the tables' owner, which RLS does not restrict.

### 2.4 Migrations history

| Migration ID | What it did |
|---|---|
| `43657157521f` | Initial models: courses, classes, students, assessments, questions |
| `7edff4725479` | Cross-table ownership integrity constraints (composite FKs); ordering of this migration matters |
| *(subsequent)* | Added course_policies, course_outcomes, program_outcomes, program_specific_outcomes, co_po_mappings, marks_uploads, student_marks, attainment_calculations, question_attainments, co_attainments, reports, documents |
| `c0e8a71d2b34` | Added `classes.setup_status` ('draft' \| 'active', default 'active'), `classes.archived_at` (DateTime nullable), and `assessments.archived_at` (DateTime nullable) for T0.8 lifecycle. |
| `e1f893d9a102` | Remove duplicate question sets (per assessment keep referenced by marks, else newest) and duplicate calculations (keep newest); add `uq_questions_assessment_question_no` UNIQUE(assessment_id, question_no) constraint (T0.4). |
| `f3a9c4d7b215` | T0.14: deletes already-archived classes and assessments with their whole trees (and their report files), then drops `classes.archived_at`, `assessments.archived_at` and their indexes. Irreversible data delete. Applied. |
| `a7d2e5b91c40` | T0.15: adds `courses.display_name`, `classes.abbreviation`, `classes.display_name`; backfills abbreviations (course: existing value or the name cut to 15 characters; class: division + semester, e.g. "A-S3") and makes them NOT NULL; drops `courses.program` (irreversible); backfills `classes.year_of_study` from semester and the date of CP-sourced assessments that have none (from their course policy's creation date). Applied. |
| `b4e8f1a6d372` | UX-04: adds `slug` to `courses`, `classes` and `assessments`; backfills existing rows (oldest row keeps the plain slug, later clashes get "-2", "-3"); makes it NOT NULL; adds `uq_courses_slug`, `uq_classes_course_slug`, `uq_assessments_class_slug`. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `d5c2a8f4e961` | T1.1: creates `users`; adds `courses.owner_id` (nullable FK → users, SET NULL) and `ix_courses_owner_id`; replaces `uq_courses_code` / `uq_courses_slug` with `uq_courses_owner_code` / `uq_courses_owner_slug`; enables Row Level Security on every table. Existing courses stay ownerless until `scripts/seed_users.py` gives them to Admin User. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `e7b3d9c1a4f2` | T1.2: adds `review_status` (default `'DRAFT'`, CHECK), `reviewed_by` (FK → users, SET NULL), `reviewed_at` to `course_policies`; `qp_review_status`, `qp_reviewed_by`, `qp_reviewed_at` to `assessments`; nullable JSONB `provenance` to `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, `co_po_mappings`, `questions`. Existing rows become DRAFT with NULL provenance. No new table. Applied 2026-10-12. |

The repo `.venv` is empty; migrations must be run after installing dependencies in a virtualenv. On Windows:
```powershell
cd backend
python -m alembic upgrade head
```

`alembic check` (drift check) is not yet run in CI (T0.10).

### 2.5 Planned schema changes

The following changes are planned but not yet implemented — see [PLAN.md](PLAN.md) for full subtasks:

- **T2.1:** `edited_by` / `edited_at` on extracted rows (left out of the reduced T1.2).
- **T1.3:** New `jobs` table.
- **T1.5:** New `audit_log` (append-only, no UPDATE/DELETE grants).
- **T4.1:** New `attainment_configs` table.
- **T4.2:** `level` and `target_met` on `co_attainments`; `average_marks` on `question_attainments`; new `po_attainment` and `class_attainment_rollups` tables.

## 3. Known issues

- **B-04** — Duplicate question sets may pair a question with a CO from a different policy, breaking FK and causing 500. → [PLAN.md T0.4](PLAN.md) (DONE)
- **B-21** — RESTRICT FKs make deletion impossible once any data exists. → [PLAN.md T0.8](PLAN.md), solved by application-level cascading deletes in [T0.14](PLAN.md) (DONE)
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
| 2026-10-11 | T0.8 migration revision `c0e8a71d2b34`: added `classes.setup_status` ('draft' \| 'active'), `classes.archived_at`, `assessments.archived_at`; draft and archive lifecycle query filtering implemented. | PLAN.md T0.8 |
| 2026-10-11 | T0.13 Course policy replacement atomic transaction (DEC-27): enforced 1 CP per class; atomic wipe of dependent rows (reports, calculations, marks uploads, student marks, students, questions, assessments, old CP) and disk report files before saving new CP; removed CP version history and delete-old-version endpoints. | PLAN.md T0.13 |
| 2026-10-11 | T0.4 Alembic migration `e1f893d9a102`: deduplicated question sets and extra calculations per assessment; added `uq_questions_assessment_question_no` UNIQUE(assessment_id, question_no) constraint; atomic replace for QP and marks deletes dependent rows in one transaction (DEC-28). | PLAN.md T0.4 |
| 2026-10-11 | T0.14 (DEC-32): application-level cascading deletes (`services/cascade_delete.py`); `archived_at` removed from the `Class` and `Assessment` models; migration `f3a9c4d7b215` written (not yet applied) to delete archived rows with their trees and drop the columns. | PLAN.md T0.14 |
| 2026-10-11 | T0.15 (DEC-33): models gained `courses.display_name`, `classes.abbreviation`, `classes.display_name`; `courses.abbreviation` is NOT NULL; `courses.program` removed; `classes.year_of_study` is derived from semester. Migration `a7d2e5b91c40` written (not yet applied). | PLAN.md T0.15 |
| 2026-10-12 | UX-04 (DEC-34): `slug` columns on `courses`, `classes`, `assessments` with per-parent unique constraints, assigned by `models/slugs.py`; migration `b4e8f1a6d372` written (not yet applied). | PLAN.md UX-04 |
| 2026-10-12 | T1.1 (DEC-36): new `users` table; `courses.owner_id`; course code and slug unique per owner; RLS enabled on every table; migration `d5c2a8f4e961` written (not yet applied). | PLAN.md T1.1 |
| 2026-10-12 | T1.2: review status columns on `course_policies` and `assessments`, nullable JSONB `provenance` on COs, POs, PSOs, CO-PO mappings and questions; migration `e7b3d9c1a4f2` written (not yet applied). | PLAN.md T1.2 |
