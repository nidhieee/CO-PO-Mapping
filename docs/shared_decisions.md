# Shared decisions

This is the team's one place for project decisions: what was decided, why, by whom, and what is still waiting for an answer. Decisions are made by the team (Nidhi, Manav) and no external approval is needed. New decisions get the next ID; never delete a row — mark it "Superseded by DEC-xx" instead. When an open question is answered, move it to Part A and note the ID it came from.

## Part A – Decisions made

| ID | Date | Decision | Why | Decided by | Status | Affects | Source |
|---|---|---|---|---|---|---|---|
| DEC-01 | unknown | Frontend never talks to Supabase directly; all data goes through the FastAPI /api/v1 routes. | Security: keeps Supabase credentials server-side only. | — | Proposed | Architecture | Audit of 2026-09-30 (§2) |
| DEC-02 | unknown | Database is Supabase Postgres via SQLAlchemy; schema changes only through Alembic migrations. | Reproducibility and rollback safety. | — | Proposed | Architecture | database-schema.md |
| DEC-03 | 2026-09-10 | Frontend routes use UUIDs instead of slugs (e.g. `/courses/[uuid]`). | Required zero backend changes and fixed collision bugs (two different courses both had a class called "te-comp-a"). | Manav | Agreed | Routing, courses-and-classes.md | Audit of 2026-09-30 (§3); manav_work.md |
| DEC-04 | unknown | CP/QP extraction uses a local Ollama model (`qwen2.5:7b`). | Privacy: document text (but never student data) goes only to a local model. Open question D-13 may change this. | — | Proposed | parsing.md | ai-integration.md |
| DEC-05 | 2026-10-10 | Documentation convention: one module doc per area in docs/ (current reality only); PLAN.md for all work; shared_decisions.md for decisions. Module docs never contain solutions; they link to PLAN.md IDs. PLAN.md never re-describes how the system works; it links to the module doc instead. | Single source of truth per type of information. | Nidhi | Agreed | Docs | This refactor |
| DEC-06 | 2026-09-09 | Strength normalization converts int, numeric string, or H/M/L to 1/2/3 (3 = High). | Prevents crash on "H"/"M"/"L" (`int("H")` ValueError) and handles both formats output by the LLM. | Manav | Agreed | parsing.md, T0.5 | manav_work.md |
| DEC-07 | 2026-09-09 | Upload size limit of 20 MB applied at all 5 upload sites. | DOS prevention: without a limit a multi-hundred-MB file would be fully buffered into memory. | Manav | Agreed | setup-and-architecture.md | manav_work.md |
| DEC-08 | 2026-09-10 | A simple average of the per-CO percentages is used as the "overall attainment %" figure in the UI (flagged as an assumption in `services/attainment.ts:overallAttainmentPercentage()`). | Nothing specifies what the formula should be; invented it rather than showing nothing. This will be replaced by the proper formula from D-4 when T4.1 is done. | Manav | Proposed | attainment.md, T4.1 | manav_work.md |
| DEC-09 | unknown | A CoursePolicy is never overwritten — every upload is a new row, so historical CP versions survive. | Preserves history and provenance. | — | Proposed | courses-and-classes.md, database.md | manav_work.md |
| DEC-10 | unknown | `Question.class_id` and `CourseOutcome.class_id` are denormalized. | So that `QuestionCOMapping` can enforce via a composite FK that a Question can only map to a CO from the same class — structurally impossible at the database level, not just checked in application code. | — | Agreed | database.md | manav_work.md |
| DEC-11 | unknown | `StudentMark.marks` is nullable (NULL = "no mark recorded", 0 = "scored zero"). | To distinguish unrecorded marks from zero scores; the pipeline is careful never to conflate the two. | — | Agreed | assessments.md, database.md | manav_work.md |
| DEC-12 | 2026-09-09 | Optional API-key gate for `/api/v1/*` via `require_api_key` dependency. No-op when `API_KEY` env var is unset. | Provides basic auth before full auth is built (T1.1). | Manav | Agreed | setup-and-architecture.md, T0.9 | manav_work.md |
| DEC-13 | 2026-09-09 | CORS `allow_credentials=False`. | Nothing uses cookie/session auth; the flag was misleading. | Manav | Agreed | setup-and-architecture.md | manav_work.md |
| DEC-14 | unknown | `Assessment.type` is stored as a free-form string, not a Postgres enum. | Allows new assessment types (e.g. "Mini Project") without a migration. Frontend enforces its own fixed list of 8 types in `AddAssessmentModal.tsx`. | — | Proposed | assessments.md | students-assessments.md |
| DEC-15 | unknown | UUIDs as primary keys across all tables. | Prevents ID enumeration and eases distributed data generation. | — | Agreed | database.md | database-schema.md, courses-classes.md |
| DEC-16 | unknown | One `services/*.py` file per domain; routes are only allowed to import from services. | Clean layering; routes never touch ORM objects directly. | — | Agreed | setup-and-architecture.md | manav_work.md |
| DEC-17 | 2026-09-30 | Use copy-on-write versioning for approved artifacts (editing an APPROVED item creates a new DRAFT; old version stays referenced by old calculations). Works *with* the existing RESTRICT foreign keys rather than loosening them. | Prevents retroactive changes to data used in accreditation calculations. | Manav | Proposed | database.md, T1.2 | Audit of 2026-09-30 (§6) |
| DEC-18 | 2026-09-30 | Use a Postgres `jobs` table with a `FOR UPDATE SKIP LOCKED` worker process for background extraction. Redis is not needed at this scale, and the 4 GB GPU limits to one LLM call at a time anyway. | Simplicity; avoids an additional Redis dependency. | Manav | Proposed | parsing.md, T1.3 | Audit of 2026-09-30 (§6) |
| DEC-19 | 2026-09-30 | An `attainment_configs` table layered institution → program → course → class (not hard-coded constants). Each calculation stores a snapshot of the settings. | Allows different institutions/programs to use different rules; makes calculations reproducible. | Manav | Proposed | attainment.md, T4.1 | Audit of 2026-09-30 (§6) |
| DEC-20 | 2026-09-30 | The attainment workbook uses live Excel formulas (not pre-computed values), verified by CI recalculating in LibreOffice headless and comparing with the engine within 0.01. | Auditors can change one mark and see CO/PO values update consistently; the engine is the source of truth for the UI, the workbook is the source for auditors. | Manav | Proposed | attainment.md, T4.3 | Audit of 2026-09-30 (§10) |
| DEC-21 | 2026-10-10 | Deployment (T5.4) is intentionally the last task in the plan; until then the app runs locally only. | Avoids premature exposure of an insecure system. | Nidhi | Agreed | setup-and-architecture.md | PLAN.md |
| DEC-22 | 2026-10-11 | Assessment "description" field removed from UI forms and API request/response schemas; database column kept intact (no migration). | Assessments only require Name, Type, Total Marks, and Date for academic workflow and attainment; description was unused. | Nidhi | Agreed | assessments.md, PLAN.md | User request |
| DEC-23 | 2026-10-11 | `.xls` files are not supported; only `.xlsx` is accepted for marks uploads. Uploads of `.xls` fail immediately with HTTP 400 and migration guidance ("Old .xls format is not supported. Save the file as .xlsx and upload again."). | Avoids adding `xlrd` dependency and parsing legacy binary formats; openpyxl supports `.xlsx` natively. | Nidhi | Agreed | marks.py, setup-and-architecture.md, PLAN.md | D-15 (Q15) |
| DEC-24 | 2026-10-11 | Legacy routes (`/extract`, `/attainment`, `/attainment/report`) kept behind `ENABLE_LEGACY_ROUTES`, off by default. | Prevents unauthenticated exposure and blocking server operations by default while keeping backwards compatibility opt-in. | Nidhi | Agreed | main.py, setup-and-architecture.md, PLAN.md | D-16 (Q16) |

## Part B – Decisions needed (decided by the team (Nidhi, Manav))

Full wording in PLAN.md §5 (Phase 4 design) and here. Fill in the answer and date when decided.

| ID | Question | Blocks | Answer |
|---|---|---|---|
| D-1 (Q1) | Can every teacher see every course in the department, or only their own? Multiple institutions? | T1.1 | |
| D-2 (Q2) | Does the teacher approve their own CP/QP, or must a coordinator/HOD approve? Is a second reviewer needed? | T1.1, T2.1 | |
| D-3 (Q3) | Threshold (40% of max — is that the institution's rule?), level bands (e.g. L1/L2/L3 at 50/60/70% of students), same target for every CO, absent students excluded or zero? | T4.1 | |
| D-4 (Q4) | CO→PO formula: strength-weighted average of CO levels (Σ(strength × CO level) / Σstrength), or something else? Multi-CO question: full weight to each CO (today) or split? | T4.1 | |
| D-5 (Q6) | How to combine assessments (CP weights?), end-sem exam handling (usually no question-level marks), direct/indirect split (e.g. 80/20), is a course exit survey in scope now? | T4.1 | |
| D-6 (Q7) | Marks-only assessments (Project, Lab, Presentation): map to teacher-chosen COs (CP §4.4 table) or exclude from attainment? | T0.12, T4.1 | |
| D-7 (Q8) | Student attempts more optional questions than allowed: take best k, first k, or reject the row? | T4.1 | |
| D-8 (Q5) | Multi-set papers (Set A/B/C): model one question set per paper set, with a "Set" column in the marks template? | T2.6, T3.2 | |
| D-9 (Q10) | One CP per course+year shared by all divisions (copy or link), or per class as today? | T2.5 | |
| D-10 (Q11) | Correcting marks: in-app cell edits with a reason (audited), or only by re-uploading? | T3.4 | |
| D-11 (Q9) | Is the SAP ID the canonical student identifier? What's its format? Should a student be one record across courses (global table) or one per class as today? | T3.1 | |
| D-12 (Q12) | Can you add `NBA_Data_Collection_Template_DLD_DJ.xlsx` and the scope addendum to the repo? Must reports match that layout exactly? | T0.6, T4.4 | |
| D-13 (Q13) | Local-only Ollama required (privacy or cost), or may CP/QP text (no student data) go to a hosted model? What GPU will the deployed system have? | QF-4, T2.6 | |
| D-14 (Q14) | Retention and privacy: how long must source files, marks and reports be kept? Any rules on where data is stored (Supabase region)? India's DPDP Act 2023. | T5.2 | |
| D-15 (Q15) | Is `.xls` still needed? Must DOCX question papers be supported now? | T0.1, T2.6 | `.xls` not supported; `.xlsx` only (DEC-23). DOCX TBD. |
| D-16 (Q16) | OK to delete the legacy `/extract`, `/attainment`, `/attainment/report` routes entirely? | T0.9 | Legacy routes kept behind `ENABLE_LEGACY_ROUTES`, off by default (DEC-24, decided by Nidhi). |
| D-17 (Q17) | Is the current Supabase data real or test? This decides whether the T0.4 and T1.2 migrations need careful data migration or can reset. (Today: test.) | T0.4, T1.2 | |
| D-18 (new) | Mapping-strength scale: is "1 = High, 3 = Low" in the MPMC CP intentional or a typo? Do other CPs use it? (NEW-05) | QF-5 | |
