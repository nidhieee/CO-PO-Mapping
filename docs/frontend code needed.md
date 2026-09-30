# Frontend Code Needed

Backend capabilities discovered during integration (2026-09-10) that have no frontend surface today. None of these were built in this pass — no UI element currently exists to trigger them, and adding one wasn't required to connect the workflows that already had a UI. Documented here rather than added speculatively, per "don't add UI the user didn't ask for."

## FE-001 — No UI to browse a class's Student roster

**Backend functionality that exists:** `GET /api/v1/classes/{class_id}/students` → `StudentRead[]` (`routes/students.py`). Students are created implicitly the first time a Marks workbook that mentions them is uploaded (`_get_or_create_student` in `services/marks_upload_service.py`).

**Why it's not accessible today:** There is no "Students" tab/page anywhere in the class dashboard or workspace — the only frontend concept of student count is the manually-entered `strength` field on a Class (used purely for display, never reconciled against real `Student` rows).

**Where it logically belongs:** A tab or section on the class dashboard page (`/{courseSlug}/{classSlug}`), alongside the existing Assessments grid.

**Required UI:** A simple list/table (identifier, name), fetched via `GET /classes/{id}/students` (a service function isn't written yet — would be a one-line addition to `services/students.ts`, which already has `listStudentsForClass`). Loading/empty states can reuse the existing `Skeleton`/`EmptyState` patterns already used elsewhere.

**Permissions:** None beyond whatever the rest of the app already requires (see `BE-001` — there's no auth to gate this behind yet anyway).

---

## FE-002 — No UI to view a Course Policy's persisted detail

**Backend functionality that exists:** `GET /api/v1/classes/{class_id}/course-policies` (history list, `CoursePolicySummary[]`) and `GET /api/v1/course-policies/{id}` (full detail: COs, POs, PSOs, CO-PO/PSO mapping strengths — `CoursePolicyRead`).

**Why it's not accessible today:** The only frontend interaction with a Course Policy is uploading the PDF once, from the "Add Class" form — the extracted COs/POs/mapping table this pass now actually persists to the database (previously the uploaded file was silently discarded) is never shown to the user anywhere. There's also no way to see that a class's Course Policy history has more than one entry (e.g. after a re-upload/revision), even though the backend explicitly preserves every version.

**Where it logically belongs:** A "Course Policy" section on the class dashboard page, or its own sub-page, showing the current (most recent) policy's COs/POs/mapping table, with a way to browse older versions from the history list.

**Required UI:** A read-only detail view — a COs list, a POs/PSOs list, and a mapping strength grid (CO rows × PO/PSO columns, cell = strength 1–3) — this is essentially the same shape as the "Mapping" sheet in the generated Excel report (`modules/report/report_generator.py`'s `_write_mapping_sheet`), so that's a reasonable visual reference. Backend calls: `getCoursePolicy` (already in `services/coursePolicies.ts`) plus `listCoursePoliciesForClass` (already in `services/classes.ts`) for the history dropdown.

---

## FE-003 — No UI to browse or delete past Marks Uploads

**Backend functionality that exists:** `GET /api/v1/assessments/{id}/marks-uploads` (list, most-recent-first, each with `student_count`) and `DELETE /api/v1/marks-uploads/{id}` (`routes/marks.py`).

**Why it's not accessible today:** The assessment workspace's "Generate Attainment" flow uploads a fresh Marks workbook every time Generate is clicked — there's no way to see prior uploads for an assessment, or to delete/replace a bad one, from the UI. (The backend's own docs note the intended correction workflow is delete-then-reupload, but nothing surfaces that today.)

**Where it logically belongs:** Inside the assessment workspace, perhaps as a small "Upload History" expandable section near the Statistics/Tables area (only meaningful once at least one upload exists).

**Required UI:** A list (uploaded date, status, student count) with a Delete action per row (would need a confirmation, same pattern as `DeleteConfirmationModal.tsx`) — note the backend returns 409 if an `AttainmentCalculation` still references the upload being deleted, so the UI would need to surface that the same way Course/Class/Assessment delete already do in this pass.

**Priority:** Low — the primary upload-and-generate flow works without this; it's a data-management convenience.

---

## FE-004 — No UI to browse attainment-calculation or report history

**Backend functionality that exists:** `GET /api/v1/assessments/{id}/attainment-calculations` (list, most-recent-first — the backend never overwrites a calculation, each Generate creates a new one) and report metadata via `GET /api/v1/reports/{id}`.

**Why it's not accessible today:** The workspace page only ever holds the single calculation it just ran, in local React state — refreshing the page loses it entirely (Generate becomes re-clickable again, but the previous run's numbers are gone even though they still exist in the database). There's no way to see "what did attainment look like the last time I ran this" without immediately re-generating.

**Where it logically belongs:** The assessment workspace page could, on load, check for an existing most-recent calculation (`GET .../attainment-calculations`, take `[0]`) and restore the Statistics/Tables/Charts view from it directly, instead of only ever showing results from an in-session Generate click. That's a reasonable, low-risk addition (reusing exactly the rendering this pass already built) — flagged here rather than silently added, since "restore and show past results on load" is a small behavior change beyond what was asked (wire the button), even though it's an easy one.

---

## FE-005 — Quiz assessment type's manual CO-mapping modal is disconnected from real extraction

**Not a missing backend capability — a mismatch surfaced during integration, recorded here since it needs a product decision.**

**Component:** `components/assessment-workspace/templates/QuizAssessmentTemplate.tsx` / `QuestionMappingModal.tsx`.

**Current behavior:** For Quiz-type assessments, the UI requires clicking through a "Map Questions" modal — a fixed grid of questions `"1"`–`"12"` against fixed COs `"CO1"`–`"CO6"` — before Generate is enabled. This mapping is manual, hardcoded, and (both before and after this integration pass) never sent anywhere; it's purely a local UI gate.

**Why it's now actually misleading:** The real backend QP upload (wired up this pass, used for Midterm and Quiz alike) auto-extracts the *actual* question numbers and their *actual* CO mappings from the uploaded PDF via AI — for a real quiz with, say, 8 questions, the manual modal's 12 fixed rows don't even correspond to what's really in the file.

**What wasn't done and why:** Removing or redesigning this modal would be changing existing frontend UX/gating behavior beyond "wire the button to real data," which was explicitly out of scope. The modal and its gate were left exactly as they were.

**Recommended next step:** A product decision on whether to (a) remove the manual mapping step for Quiz entirely now that real extraction exists, (b) repurpose the modal into a *review/correction* UI over the real extracted mapping (fetched via `GET /assessments/{id}/questions`, showing real `question_no`/`co_codes`), or (c) keep it as-is if there's a reason for a manual pre-check independent of the AI extraction that isn't apparent from the code alone.
