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
| `users` | `id` UUID PK (= the Supabase auth user id, never generated here), `email` TEXT UNIQUE, `full_name` TEXT, `role` TEXT ('ADMIN' \| 'FACULTY', default 'FACULTY', CHECK), `is_active` BOOLEAN (default true), `must_change_password` BOOLEAN (default false), `last_sign_in_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | One row per person: created by an admin in the admin panel (T1.6), or on a person's first authenticated request (T1.1). No password is stored; Supabase Auth owns credentials. `is_active = false` = deactivated: the API answers 401 whatever the token. `must_change_password = true` = the user still has the temporary password an admin gave them. `last_sign_in_at` is copied from the access token's issue time, at most once an hour. Deleting a row sets `courses.owner_id`, the reviewer columns and `audit_log.actor_id` to NULL and removes the user's `jobs`. |
| `courses` | `id` UUID PK, `owner_id` UUID FK→users (nullable, ON DELETE SET NULL), `code` TEXT (unique per owner), `name` TEXT (full name), `abbreviation` TEXT NOT NULL, `display_name` TEXT ('full' \| 'abbreviation', default 'full'), `department` TEXT, `credits` NUMERIC, `slug` TEXT NOT NULL | Subjects; no year. Each belongs to one teacher (`owner_id`, T1.1); a NULL owner means "not assigned yet" and only an ADMIN sees it. |
| `classes` | `id` UUID PK, `course_id` FK→courses, `academic_year` TEXT, `class_name` TEXT (full name), `abbreviation` TEXT NOT NULL, `display_name` TEXT ('full' \| 'abbreviation', default 'full'), `division` TEXT, `semester` TEXT, `year_of_study` INT (derived from semester), `setup_status` TEXT ('draft' \| 'active'), `slug` TEXT NOT NULL | A specific offering of a course. Draft offerings hidden until CP extracted (T0.8). |
| `students` | `id` UUID PK, `class_id` FK→classes, `student_identifier` TEXT, `name` TEXT, `sap_id` TEXT NULLABLE, `roll_no` TEXT NULLABLE | `student_identifier` unique within a class. `sap_id` is the student key (T3.2, DEC-79): digits only (CHECK `ck_students_sap_id_digits`), unique per class (`uq_students_class_sap_id`; NULL for older students whose identifier is not all digits). Created / updated by saving a marks template (see assessments.md); no separate roster (T3.1 dropped). |
| `assessments` | `id` UUID PK, `class_id` FK→classes, `name` TEXT, `type` TEXT (free-form, DEC-14), `total_marks` INTEGER, `status` TEXT, `slug` TEXT NOT NULL | Archived rows hidden from default lists (T0.8). Status accepts any string today (B-22). |
| `documents` | `id` UUID PK, `class_id` FK→classes NULLABLE, `name` TEXT, `storage_path` TEXT NULLABLE | `storage_path` is never set: original files are not stored (T1.4 dropped, DEC-41); the row keeps the file name, size and SHA-256. Report documents have `class_id = NULL`, creating orphans. |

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
| `questions` | `id` UUID PK, `assessment_id` FK→assessments, `class_id` FK→classes (denormalized, DEC-10), `question_no` TEXT, `text` TEXT, `max_marks` NUMERIC, `section` TEXT, `parent_question_id` FK→questions NULLABLE, `choice_group` TEXT NULLABLE, `display_order` INTEGER, `group_id` UUID NULLABLE | `UNIQUE(assessment_id, question_no)` enforced (T0.4, migration `e1f893d9a102`). Exactly one question set per assessment. `parent_question_id` is never written by extraction; the review API (T2.1) sets it. `group_id` is the optional group the question belongs to: composite FK `(group_id, assessment_id)` → `question_groups (id, assessment_id)`, RESTRICT, so a group never holds another paper's question. `choice_group` is never read in calculations (B-12). |
| `question_groups` | `id` UUID PK, `assessment_id` FK→assessments (CASCADE), `label` TEXT, `choose_count` INTEGER (CHECK ≥ 1), `created_at` | Optional-question groups, "attempt `choose_count` of the members" (T2.1, DEC-48). Members point here through `questions.group_id`. The API keeps 2 ≤ members and choose_count ≤ members − 1; validation reports a group that broke it later. Deleting or replacing the question paper deletes its groups; deleting the assessment cascades. RLS on. |
| `question_co_mappings` | `question_id` FK, `co_id` FK, composite PK | Enforces same-class ownership via composite FK. A question can map to multiple COs. |
| `marks_uploads` | `id` UUID PK, `assessment_id` FK, `upload_file_name` TEXT, `status` TEXT, `template_version` TEXT NULLABLE, `file_hash` TEXT NULLABLE | Template uploads (T3.2) write `template_version` (`"1"`) and `file_hash` (SHA-256 of the file); legacy rows have NULL. |
| `student_marks` | `id` UUID PK, `marks_upload_id` FK, `student_id` FK, `question_id` FK, `marks` NUMERIC NULLABLE, `absent` BOOLEAN NOT NULL default false | `marks` is nullable (DEC-11): NULL = blank in the sheet (what counts as attempted is decided at Generate, per top-level question, DEC-107), 0 = scored zero. `absent` (T3.2): the cell said AB; `marks` is NULL then. A marks-only assessment's marks sit on one hidden question row "Marks" (`questions.raw_data.marks_only_total`). |
| `student_mark_sets` | `id` UUID PK, `marks_upload_id`, `student_id`, `assessment_id`, `class_id`, `set_label` VARCHAR NOT NULL | M2.5b (DEC-112): the set (A, B …) each student wrote, one row per student of a marks upload of a several-set paper (UNIQUE `marks_upload_id, student_id`; index on `assessment_id`). Composite FKs, all ON DELETE CASCADE: (`marks_upload_id`, `assessment_id`) and (`marks_upload_id`, `class_id`) → `marks_uploads`, (`student_id`, `class_id`) → `students` — so replacing or deleting the marks, deleting the assessment, the class or the student removes it (the assessment wipe also deletes it explicitly). RLS on. No rows for a one-set paper; a student without a row counts with the primary set. Written by the template upload and the marks review (set edit, add / remove student). |

#### Attainment

| Table | Key columns | Notes |
|---|---|---|
| `attainment_calculations` | `id` UUID PK, `assessment_id` FK, `threshold_pct` NUMERIC, `status` TEXT | Does not record which CP or QP version was used (T1.2). |
| `question_attainments` | `id` UUID PK, `calculation_id` FK, `question_id` FK, `attempted_count` INTEGER, `passed_count` INTEGER, `attainment_pct` NUMERIC | |
| `co_attainments` | `id` UUID PK, `calculation_id` FK, `co_id` FK, `attainment_pct` NUMERIC | No `level` or `target_met` columns yet (T4.2). |
| `reports` | `id` UUID PK, `assessment_id` FK, `calculation_id` FK, `file_path` TEXT NULLABLE | `file_path` is a relative local-disk path (B-15). No `kind`, `version` or `generated_by`. |

#### Background jobs

| Table | Key columns | Notes |
|---|---|---|
| `jobs` | `id` UUID PK, `kind` TEXT ('cp_extract' \| 'qp_extract', CHECK), `status` TEXT ('queued' \| 'running' \| 'succeeded' \| 'failed', default 'queued', CHECK), `owner_id` FK→users (CASCADE), `class_id` FK→classes NULLABLE (CASCADE), `assessment_id` FK→assessments NULLABLE (CASCADE), `replace` BOOLEAN, `temp_file_path` TEXT NULLABLE, `original_filename` TEXT, `step` TEXT NULLABLE, `steps_total` INT, `step_index` INT, `error` TEXT NULLABLE, `result` JSONB NULLABLE, `attempts` INT, `heartbeat_at`, `created_at`, `started_at`, `finished_at`, `dismissed_at` TIMESTAMPTZ | One row per Course Policy / Question Paper extraction (T1.3). `owner_id` is who uploaded; the worker saves as that user. A CP job targets `class_id`; a QP job targets `assessment_id` (with `class_id` = the assessment's class). `error` is user-safe text; `result` holds what was saved (ids, validation, auto-created assessments). `temp_file_path` is cleared when the job finishes and the file is deleted. Deleting the class / assessment deletes its jobs (database-level CASCADE, unlike the RESTRICT keys elsewhere: a job is not academic history). Partial unique indexes `uq_jobs_active_cp_per_class` (`class_id` WHERE kind = 'cp_extract' AND status IN ('queued','running')) and `uq_jobs_active_qp_per_assessment` (`assessment_id`, same for 'qp_extract') allow one active job per target; `ix_jobs_status_created_at` serves the worker's "oldest queued" lookup. `dismissed_at` (T2.5): a failed job the teacher dismissed, or one a newer CP / QP superseded; the `/jobs/active` endpoints return the latest failed job only while it is NULL. RLS enabled, no policies. |

#### Deleted users

| Table | Key columns | Notes |
|---|---|---|
| `deleted_users` | `user_id` UUID PK, `email` TEXT, `deleted_at` TIMESTAMPTZ | One row per user an admin deleted (T1.6 follow-up). No foreign key: the user it names is gone. `current_user` looks a token's subject up here when it has no `users` row: found → 401, and no row is created for it. RLS enabled, no policies. |

#### Audit log

| Table | Key columns | Notes |
|---|---|---|
| `audit_log` | `id` UUID PK, `occurred_at` TIMESTAMPTZ, `actor_id` FK→users NULLABLE (SET NULL), `actor_email` TEXT NULLABLE, `action` TEXT, `entity_type` TEXT, `entity_id` UUID NULLABLE, `course_id` UUID NULLABLE, `class_id` UUID NULLABLE, `before` JSONB NULLABLE, `after` JSONB NULLABLE, `summary` TEXT, `request_id` UUID NULLABLE | One row per write (T1.5, DEC-43), added in the same transaction as the change. **Append-only:** the trigger `audit_log_append_only` raises on UPDATE and DELETE; it lets through only `actor_id` becoming NULL with every other column unchanged (a removed user). TRUNCATE is not a row operation and still works (`scripts/reset_data.py`). **No foreign keys** on `entity_id`, `course_id`, `class_id`, so entries survive the cascading delete of what they describe; `actor_email` is a copy for the same reason. `actor_id` NULL = the system or a removed user. `action` is e.g. `course.create`, `cp.replace`, `marks.upload`; `entity_type` is `course`, `class`, `assessment` or `course_policy` (marks, attainment and report actions are entries of their assessment). `before` / `after`: changed fields for edits, counts and ids for bulk data — never marks or student names. `occurred_at` is the clock time of the write, not the transaction's start. Indexes: `ix_audit_log_class_occurred` (`class_id`, `occurred_at` DESC), `ix_audit_log_entity` (`entity_type`, `entity_id`), `ix_audit_log_actor` (`actor_id`). RLS enabled, no policies. |

### 2.3 Foreign key constraints and ownership

The migration `7edff4725479` ("cross-table ownership integrity constraints") added composite foreign keys of the form `(class_id, co_id) → (class_id, id) ON course_outcomes`. This makes it structurally impossible for a question in Class A to be mapped to a CO from Class B, even at the database level.

RESTRICT is used on all child FK relationships. This is intentional for accreditation history but creates a UX problem: once any data exists, deletion is impossible without first deleting children in order (B-21). T0.8 will add delete endpoints and archiving.

**Cascading deletes are done in application code (T0.14, DEC-32):** the RESTRICT keys stay as they are; `backend/services/cascade_delete.py` deletes children before parents in one transaction (reports → calculations → marks uploads / student marks → questions → assessment; then students → course policy → documents → class; then the course). So deleting a course, class or assessment removes its whole tree, and nothing can be left orphaned by a partial delete. `classes.archived_at` and `assessments.archived_at` are no longer mapped by the models; migration `f3a9c4d7b215` removes them from the database.

**URL slugs (UX-04, DEC-34):** `courses.slug`, `classes.slug` and `assessments.slug` hold the readable URL segment: lowercase, hyphenated, built from the abbreviation (or the name when there is none; assessments use the name). Uniqueness is per parent — `UNIQUE (owner_id, slug)` on courses (per owner since T1.1), `UNIQUE (course_id, slug)` on classes, `UNIQUE (class_id, slug)` on assessments — and a clash gets "-2", "-3", …. They are assigned by a session `before_flush` hook in `backend/models/slugs.py`: every new row gets one, and a row whose abbreviation/name changed gets a fresh one (kept when the new text slugifies to the same thing). Course slugs avoid the frontend's top-level routes (`dashboard`, …). Slugs are resolved to rows only by `GET /courses/by-slug/{slug}` (among the caller's own courses), `GET /courses/{course_id}/classes/by-slug/{slug}` and `GET /classes/{class_id}/assessments/by-slug/{slug}`; all foreign keys and every other endpoint keep using UUIDs.

**Ownership (T1.1, DEC-36):** `courses.owner_id` → `users.id` is the only ownership column. Everything else belongs to a course through the existing chain (class → course policy / assessments → questions → marks → calculations → reports), so no other table needed a new column. `uq_courses_owner_code` and `uq_courses_owner_slug` replace the old global `uq_courses_code` and `uq_courses_slug`; `ix_courses_owner_id` indexes the owner. The rule itself (FACULTY: own courses only; ADMIN: all; otherwise 404) is enforced in `backend/services/access.py`, not by the database.

**Review status (T1.2):** `course_policies` has `review_status` (`'DRAFT'` | `'APPROVED'`, NOT NULL, default `'DRAFT'`, CHECK `ck_course_policies_review_status`), `reviewed_by` (FK → users, SET NULL) and `reviewed_at` (timestamptz). `assessments` has the same three for its question paper: `qp_review_status` (CHECK `ck_assessments_qp_review_status`), `qp_reviewed_by`, `qp_reviewed_at`. A replaced Course Policy is a new row, so it is DRAFT again; uploading, replacing or deleting an assessment's questions resets its three columns. Since T2.4 `assessments` also has `marks_review_status` (CHECK `ck_assessments_marks_review_status`), `marks_reviewed_by` (FK → users, SET NULL, `assessments_marks_reviewed_by_fkey`) and `marks_reviewed_at` for its marks; a new, replaced or deleted marks upload resets them. `marks_uploads.validation_result` keeps, per sheet, a `skipped_row_count` (a count only). This is separate from `course_policies.status` (`VALID` / `NEEDS_REVIEW`), which is the validator's result, not a person's sign-off.

**Provenance (T1.2):** `course_outcomes`, `program_outcomes`, `program_specific_outcomes`, `co_po_mappings` and `questions` each have a nullable JSONB `provenance`: `{"method": "llm" | "regex" | "table" | "manual", "page": int | null, "source_text": str | null (at most 500 characters), "original_value": any}`. It is written when the row is saved and is never returned by the API or shown in the UI. Rows saved before T1.2 have `NULL`. An edit through the review API (T2.1) sets `method` to `"manual"` and adds `edited_by` (user id) and `edited_at`, keeping `original_value`, `page` and `source_text`; a row added by hand is `{"method": "manual", "original_value": null, …}`. A row without provenance gets one on its first edit, with the value it had before that edit as `original_value`.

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
| `a9c4e2f7b618` | T1.3: creates `jobs` with its CHECK constraints, `ix_jobs_status_created_at`, `ix_jobs_owner_id` and the two partial unique indexes; enables Row Level Security on it. No existing table changes. Applied. |
| `c3f8a1d6e925` | T1.5: creates `audit_log` with `ix_audit_log_class_occurred`, `ix_audit_log_entity`, `ix_audit_log_actor`; creates the function and trigger `audit_log_append_only` (BEFORE UPDATE OR DELETE, FOR EACH ROW) that raises; enables Row Level Security on it. No existing table changes. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `e5b1c7d4a236` | T1.6: adds `users.is_active` (NOT NULL, default true), `users.must_change_password` (NOT NULL, default false) and `users.last_sign_in_at` (nullable). Existing users stay active with no forced password change. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `f8d3a6b2c417` | T1.6 follow-up: creates `deleted_users` (`user_id` PK, `email`, `deleted_at`; no foreign keys) and enables Row Level Security on it. |
| `e4c9a2b7d518` | T2.5: adds `jobs.dismissed_at` and `assessments.qp_manual_started_at` (both nullable TIMESTAMPTZ; set when the question paper is entered by hand). Nothing backfilled. Revises `d2a7c5e8f914`. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `d2a7c5e8f914` | T2.4: adds `marks_review_status` (default `'DRAFT'`, CHECK `ck_assessments_marks_review_status`), `marks_reviewed_by` (FK → users, SET NULL), `marks_reviewed_at` to `assessments`. Existing rows become DRAFT; nothing is backfilled. Revises `c8f1b2d3e4a5`. **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `b7e4c1d9a352` | T3.2: adds `students.sap_id`, `students.roll_no` (nullable) and `student_marks.absent` (NOT NULL, default false); backfills `sap_id` from `student_identifier` where it is all digits (trimmed; the oldest student wins a clash within a class) and prints the class id and identifier of every student left without one; then CHECK `ck_students_sap_id_digits` and UNIQUE `uq_students_class_sap_id`. Revises `e4c9a2b7d518`. **Written but not yet applied** — run `python -m alembic upgrade head`. Tested on a throwaway local Postgres (upgrade, `alembic check`, downgrade / upgrade, backfill). |
| `b9e2d4f7a813` | T2.1: creates `question_groups` (CHECK `choose_count >= 1`, `uq_question_groups_id_assessment_id`, `ix_question_groups_assessment_id`, RLS on); adds `questions.group_id` with `ix_questions_group_id` and the composite FK `fk_questions_group_same_assessment` (RESTRICT). Existing questions get NULL (compulsory). **Written but not yet applied** — run `python -m alembic upgrade head`. |
| `e2b7c5a9f413` | M2.5b: creates `student_mark_sets` (composite FKs with CASCADE, UNIQUE `uq_student_mark_sets_upload_student`, `ix_student_mark_sets_assessment_id`, RLS on); downgrade drops it. Revises `d9a4f7c2e815`. **Written but not yet applied** — run `python -m alembic upgrade head`. Tested on a throwaway local Postgres (upgrade, downgrade, upgrade). |

The repo `.venv` is empty; migrations must be run after installing dependencies in a virtualenv. On Windows:
```powershell
cd backend
python -m alembic upgrade head
```

`alembic check` (drift check) is not yet run in CI (T0.10).

### 2.5 Planned schema changes

The following changes are planned but not yet implemented — see [PLAN.md](PLAN.md) for full subtasks:

- ~~**T2.1:** `edited_by` / `edited_at` on extracted rows.~~ Done inside `provenance` (§2.3), no new columns.
- ~~**T1.3:** New `jobs` table.~~ Done (§2.2, migration `a9c4e2f7b618`).
- ~~**T1.5:** New `audit_log`.~~ Done (§2.2, migration `c3f8a1d6e925`; append-only by trigger rather than by grants).
- **T4.1 (done, migration `c8f2a5e7d914`):** `question_attainment.attainment_percentage` NULL-able (a question nobody attempted has no %); new `assessment_course_outcomes` (assessment_id, co_id, class_id; composite FKs to `assessments` and `course_outcomes`, CASCADE): the COs a marks-only assessment tests (all the CP's COs by default, T4.1b; migration `d4a7e2c9b153` fills them for existing cards). No `attainment_configs` table (the rules are decided, DEC-84–DEC-90). Class CO / PO / PSO % are computed on read, not stored.
- **T4.2:** possibly `average_marks` on `question_attainments` for the class workbook. No levels / targets (DEC-85).

## 3. Known issues

- **B-04** — Duplicate question sets may pair a question with a CO from a different policy, breaking FK and causing 500. → [PLAN.md T0.4](PLAN.md) (DONE)
- **B-21** — RESTRICT FKs make deletion impossible once any data exists. → [PLAN.md T0.8](PLAN.md), solved by application-level cascading deletes in [T0.14](PLAN.md) (DONE)
- **B-22** — `Assessment.status` accepts any string; no field-level validation. → [PLAN.md T0.3](PLAN.md)
- **B-28** — `parent_question_id` and `template_version` / `file_hash` columns are never written. → [PLAN.md T0.11, T1.2](PLAN.md); `parent_question_id` written since T2.3b, `template_version` / `file_hash` since T3.2.
- Orphaned `documents` rows when `class_id` is NULL (from report documents). → no task (T1.4 dropped, DEC-41)
- `storage_path` on `documents` is never set. → by decision: original files are not stored (T1.4 dropped, DEC-41)

## 4. Open questions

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
| 2026-10-12 | T1.3 (DEC-40): new `jobs` table for background CP / QP extraction, with one-active-job-per-target partial unique indexes and RLS; migration `a9c4e2f7b618` written (not yet applied). `documents.storage_path` stays unused: original files are not stored (DEC-41). | PLAN.md T1.3 |
| 2026-10-13 | T1.5 (DEC-43): new append-only `audit_log` table (trigger rejects UPDATE / DELETE; no foreign keys to course / class / entity; RLS); migration `c3f8a1d6e925` written (not yet applied). T1.3's migration `a9c4e2f7b618` is applied. | PLAN.md T1.5 |
| 2026-10-13 | T1.6 (DEC-44): `users.is_active`, `users.must_change_password`, `users.last_sign_in_at` for the admin panel; migration `e5b1c7d4a236` written (not yet applied). | PLAN.md T1.6 |
| 2026-10-13 | T1.6 follow-up: new `deleted_users` table (ids of users an admin deleted); migration `f8d3a6b2c417` written (not yet applied). | PLAN.md T1.6 |
| 2026-10-14 | T2.1 (DEC-48): new `question_groups` table and `questions.group_id` (composite FK to a group of the same assessment) for optional "attempt k of n" groups; review edits record `manual` provenance with `edited_by` / `edited_at` and keep the extracted `original_value`; migration `b9e2d4f7a813` written (not yet applied). | PLAN.md T2.1 |
| 2026-10-15 | T2.4 (DEC-70): `assessments.marks_review_status` / `marks_reviewed_by` / `marks_reviewed_at`; migration `d2a7c5e8f914` written (not yet applied). | PLAN.md T2.4 |
| 2026-10-15 | T2.5 (DEC-73, DEC-74): `jobs.dismissed_at`, `assessments.qp_manual_started_at`; migration `e4c9a2b7d518` written (not yet applied). | PLAN.md T2.5 |
| 2026-10-16 | T3.2 (DEC-79): `students.sap_id` (digits, unique per class) and `roll_no`; `student_marks.absent`; `marks_uploads.template_version` / `file_hash` now written; migration `b7e4c1d9a352` written (not yet applied). D-11 answered: SAP ID, one record per class. | PLAN.md T3.2 |
| 2026-10-22 | M2.5b (DEC-112): `student_mark_sets` — each student's set on a several-set paper; migration `e2b7c5a9f413` written (not yet applied). | PLAN.md M2.5b |
