# Backend Code Needed

Gaps found while integrating the frontend against the existing `/api/v1/*` API (2026-09-10). Each item is backend functionality a frontend workflow needs that does not exist yet, or an architectural/business-logic question that has no answer in the current code, schema, or docs — so it's documented here rather than guessed at. See `docs/backend-audit-fixes.md` for the prior backend hardening pass, and the session's implementation summary for what *was* wired successfully.

## BE-001 — No teacher/user/auth model

**Frontend location:** `components/dashboard/AccountPanel.tsx` (Profile tab's "Save Changes", "Upload Photo"/"Remove", "Sign Out"), `components/providers/DataProvider.tsx`'s `updateTeacherProfile`.

**User action:** Editing name/designation/department/email and saving; uploading a profile photo; signing out.

**Current behavior:** 100% client-side. `updateTeacherProfile` mutates a local `TeacherProfile` object that starts from a hardcoded default (`{name: "Teacher", id: "local-teacher"}`, see `DataProvider.tsx`) — nothing persists across a page reload. Photo upload creates a local `URL.createObjectURL(file)` blob preview only. "Sign Out" just closes the account panel; there's no session to end.

**Expected behavior:** A teacher's profile (and, implicitly, who "owns" which courses/classes — today every course/class in the DB is globally visible to anyone hitting the API) should persist server-side and survive a reload; a photo should upload to real storage; sign-out should end a real session.

**Required backend workflow:** A `Teacher`/`User` table, an auth mechanism (session cookie or JWT — the existing optional `API_KEY` header gate is a blunt single-secret instrument, not per-user auth), login/logout endpoints, a profile CRUD endpoint, and a file-upload endpoint for the avatar (the existing `Document` model/storage pattern from Course Policy/Marks/Report uploads could likely be reused for this).

**Suggested endpoints:** `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/me`, `PATCH /api/v1/me`, `POST /api/v1/me/avatar`.

**Database changes:** New `teachers`/`users` table; likely a `teacher_id` FK added to `courses` (or wherever ownership should scope) if courses are meant to be per-teacher rather than global — **this scoping question itself is unresolved** and affects more than just the profile panel (e.g., should Teacher A be able to see/edit Teacher B's courses at all?).

**Assumptions/open questions:** Whether this app is meant to be single-tenant (one shared department view, no real per-user auth needed) or multi-tenant (each teacher sees only their own courses). Nothing in the existing code, schema, or product docs answers this — recommend clarifying before building anything here, since the answer changes the whole shape of the auth system.

---

## BE-002 — No "average marks" per question, and no raw per-student-mark read endpoint

**Frontend location:** `components/assessment-workspace/WorkspaceTablesSection.tsx` — "Average Marks" column in both the CO Summary and Question Summary tables (currently renders `—`).

**User action:** Viewing the assessment workspace after a successful attainment calculation.

**Expected behavior:** Each row should show the class's average marks scored on that question (and, for the CO table, presumably averaged across that CO's mapped questions).

**Why it's missing:** `AttainmentCalculationRead.question_attainments[]` (see `schemas/attainment.py` `QuestionAttainmentRead`) only carries `max_marks`, `threshold_marks`, `valid_student_count`, `students_above_threshold`, and `attainment_percentage` — no average. The raw per-student marks *are* persisted (`StudentMark.marks`, see `models/marks.py`) and a `StudentMarkRead` schema already exists in `schemas/marks.py`, but **no route returns it** — there's no way to fetch raw marks over the API at all today.

**Suggested approach (two options, either resolves this):**
1. Add an `average_marks: Decimal` field to `QuestionAttainmentRead`, computed alongside the existing threshold logic in `modules/attainment/attainment_service.py`'s `_compute_question_attainment` (it already has the raw per-student values in scope at that point) and persisted on `QuestionAttainment`/`COAttainment` the same way `attainment_percentage` is.
2. Or, expose a read endpoint for raw marks (e.g. `GET /api/v1/marks-uploads/{id}/marks` returning `StudentMarkRead[]`) and compute the average client-side — more flexible but pushes a second read + client-side aggregation onto the frontend for something the backend already has the data to do once.

**Recommendation:** Option 1 — it's a small, additive schema/service change consistent with how `attainment_percentage` is already computed and stored.

---

## BE-003 — No class-level (cross-assessment) or dashboard-level attainment/PO rollup

**Frontend location:** `components/class-dashboard/ChartsSection.tsx` — the CO Attainment and PO Attainment bar charts on the class dashboard page. Left rendering their original hardcoded placeholder data in this pass; not wired to anything real.

**User action:** Viewing a class's dashboard (`/{courseSlug}/{classSlug}`).

**Expected behavior:** Presumably a blended view of how the class is doing against each CO/PO across *all* its assessments to date — but "blended how" is not specified anywhere (average of all completed assessments' calculations? weighted by assessment marks? only the most recent assessment of each type? PO attainment isn't even computed by any existing calculation — `attainment_calc_service.py` only ever produces CO-level results, never PO-level, since PO attainment would need to fan CO attainment back out through the CO→PO mapping strengths in `co_po_mappings`, which no code currently does).

**Why this is flagged as a question, not a bug:** Inventing an aggregation rule here (which assessments count, how they're weighted, how CO→PO fan-out should work) would be guessing business logic the rules for this pass explicitly said not to do. Needs a product decision before it can be built.

**Required backend workflow (once the rule is decided):** Likely a new endpoint like `GET /api/v1/classes/{class_id}/attainment-summary` that aggregates across the class's `AttainmentCalculation` rows (and, for PO attainment, additionally joins through the class's Course Policy's `co_po_mappings`).

---

## BE-004 — No dashboard/summary aggregate endpoint

**Frontend location:** `components/providers/DataProvider.tsx`'s initial load.

**Current behavior (this pass):** The dashboard needs, for every course, its class count and total student count; every class dashboard needs its assessment list. Today this is done as `GET /courses` → `GET /courses/{id}/classes` (parallel, one per course) → `GET /classes/{id}/assessments` (parallel, one per class) — an eager N+1-shaped fan-out on every app load.

**Why it's a gap:** Fine at the app's current small scale, but doesn't scale — a teacher with 20 courses × 5 classes each is 100+ requests on every page load. No endpoint exists today that returns pre-aggregated counts.

**Suggested endpoint:** `GET /api/v1/courses?include=class_count,student_count` (or a dedicated `GET /api/v1/dashboard`) returning courses with `number_of_classes`/`student_count` already computed server-side (a `COUNT` + `JOIN`, trivial compared to N+1 round trips).

**Priority:** Low — optimization, not a missing feature. Not blocking anything today.

---

## BE-005 — Undefined attainment semantics for "Marks-Only" assessment types

**Frontend location:** `app/(teacher)/[courseSlug]/[classSlug]/[assessmentSlug]/page.tsx` — assessment types Project/Research/Presentation/Tutorial/Practical/Class Participation (`MARKS_ONLY_TYPES`).

**Current behavior:** These types never collect a Question Paper in the UI (`MarksOnlyAssessmentTemplate` only uploads Marks). The real attainment pipeline this pass wires up calls `POST .../attainment-calculations` regardless of type — for a Marks-Only assessment, no `Question`/`QuestionCOMapping` rows exist (since no QP was ever uploaded), so the calculation will find nothing to match marks columns against and the backend's own `CalculationFailureError` (422, "no questions matched any marks columns") will surface as a real, honest error in the UI.

**The open question:** What *should* "attainment" mean for an assessment type with no Question→CO structure at all? Options: (a) it's simply not applicable and Generate should be disabled/hidden for these types, (b) compute a single pass/fail-style attainment straight off `marks / total_marks` against the assessment's own threshold with no CO breakdown, (c) something else. Nothing in the existing code or schema answers this, so it wasn't guessed — Generate is left enabled and will currently just surface the calculation-failure error.

---

## BE-006 — No support/FAQ backend (may be a non-issue)

**Frontend location:** `components/dashboard/AccountPanel.tsx`, Help tab — "FAQ", "Contact Support", "Report an Issue" buttons have no `onClick` handler at all.

**Note:** Unclear whether these were ever meant to hit a real backend (a ticketing system, a CMS-backed FAQ) or are just placeholder UI for links that don't exist yet (e.g., `mailto:` links, or static content). Flagging rather than guessing; if they're meant to be real, they'd need their own spec once the intent is confirmed.
