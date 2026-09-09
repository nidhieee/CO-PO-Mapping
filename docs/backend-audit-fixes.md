# Backend Audit Remediation — 2026-09-09

Source: `AUDIT.md` (58 findings, 2026-09-05 audit). This document records what
was actually fixed in this pass, what was corrected as inaccurate, and what
was deliberately left out of scope. Full working plan (with file/line detail
and verification notes) is at the session's plan file; this is the durable
summary.

**Scope:** backend only, correctness + security/config hardening + repo
hygiene. No frontend files were changed in this pass — that includes the two
non-functional buttons (Download report, Delete assessment) that were
originally in scope but were later explicitly excluded.

## Corrections to the audit

Verified against current code before fixing anything; these turned out to be
stale or inaccurate and were left alone:

- **§1.1 / §6.1** — `backend/.env` is `.gitignore`d and `git log --all` shows
  it was **never committed**. Not a git-exposure issue.
- **§8.4** — `config.get_database_url()` already raises a clear
  `RuntimeError("DATABASE_URL is not set. Define it in backend/.env.")`.
- **§3.4 / §10.6** — `Input` **is** used in `AddAssessmentModal.tsx` (3 times).
  Not a dead import.
- **§5.5** — `question_service.py`'s per-question `db.flush()` is harmless:
  nothing commits until the route calls `db.commit()`, and `get_db()`'s
  `finally: db.close()` discards uncommitted work on any exception.
- **§1.3/§6.4/§7.4** — the CP LLM prompt actually instructs integer strengths
  (1/2/3), not H/M/L. The real bugs were (a) no guard against occasional
  non-compliant LLM output, and (b) `report_generator._strength_fill()` only
  matched `"H"/"M"/"L"` strings and **never matched the integers the LLM
  actually emits** — so CO-PO mapping cells in generated reports were
  silently never color-filled. Both fixed with one shared helper (below).
- **§8.1** — the live `backend/.env` only contains `DATABASE_URL`; there was
  no `OLLAMA_MODELS` line to be machine-specific in the first place. Added a
  `.env.example` anyway since the underlying "no template for other devs"
  problem is real.

## Fixes applied

### Correctness

- **Strength normalization** — added `normalize_strength()` in
  `backend/services/file_utils.py` (accepts int, numeric string, or H/M/L,
  case-insensitive → 1/2/3, else `None`). Used in
  `services/course_policy_service.py` (replacing crash-prone `int(strength)`;
  unrecognized values are now reported back in
  `validation["invalid_co_po_strengths"]` instead of crashing the upload) and
  in `modules/report/report_generator.py`'s `_strength_fill()` (fixing the
  silently-broken cell coloring described above).
- **Removed dead, division-by-zero-prone code** — deleted
  `calculate_question_attainment`/`calculate_co_attainment` from
  `modules/marks/marks_service.py` (confirmed unused anywhere), and the
  now-unused `pandas`/`BytesIO` imports.
- **Marks validation silent-failure fix** — `marks_service.py`'s per-sheet
  exception branches now attach a `"validation": {"valid": False, ...}` block,
  so `marks_upload_service.py`'s existing `all_valid` check correctly flags a
  totally-failed sheet as `NEEDS_REVIEW` instead of silently treating it as
  valid (previously `sheet.get("validation", {}).get("valid", True)` defaulted
  to `True` for an errored sheet).
- **Report disk-write safety** — `services/report_service.py` now wraps the
  `.xlsx` write in `try/except OSError`, raising a new
  `ReportGenerationError` (mapped to HTTP 500). Since the route only commits
  after this function returns, a write failure now means the Report/Document
  rows are never persisted — removing the common orphaned-file case.
- **Report `Document.class_id`** — now set from
  `calculation.assessment.class_id` instead of always `None`.
- **Assessment PATCH null-clearing** — `routes/assessments.py` now calls
  `body.model_dump(exclude_unset=True)`, and
  `assessment_service.update_assessment` applies every provided field
  unconditionally, so `{"date": null}` now actually clears the field while an
  omitted field is left untouched.
- **Cross-module coupling** — renamed `_normalize_question_id` →
  `normalize_question_id` in `modules/attainment/attainment_service.py` and
  its 3 import sites; it was already a shared utility, just mislabeled
  private.
- **`count_students_for_upload`** — now a `COUNT(DISTINCT ...)` at the DB
  level instead of fetching every student ID into Python.

### Security & config

- **Upload size limit** — added `MAX_UPLOAD_BYTES` (20MB) and
  `read_upload_limited()` (streams in 1MB chunks, rejects as soon as the
  limit is crossed) in `file_utils.py`; applied at all 5 upload call sites
  (`routes/course_policies.py`, `routes/marks.py`, `routes/questions.py`,
  `main.py`'s `/extract` and `/attainment`). New `PayloadTooLargeError` → 413.
- **Optional API-key gate** — `main.py` now has a `require_api_key`
  dependency applied to `/api/v1/*`. No-op while `API_KEY` is unset (today's
  behavior); once set, every request needs a matching `X-API-Key` header.
- **CORS** — `allow_credentials` set to `False` (nothing uses cookies/sessions).
- **`.env.example`** — added, documenting `DATABASE_URL`, `OLLAMA_MODELS`,
  `OLLAMA_NUM_CTX`, `API_KEY`.
- **`OLLAMA_NUM_CTX`** — both `llm_client.py` copies (cp, qp) now read this
  env var instead of hardcoding `16384`.
- **`OUTPUT_DIR`** — resolved relative to `backend/` (`Path(__file__)`-based)
  instead of the process's working directory.
- **LLM retry** — both `llm_client.py` copies retry once (2s backoff) on a
  transient `ConnectionError`/`Timeout` before failing.
- **Ollama startup error** — now mentions `ollama pull qwen2.5:7b` and
  checking `OLLAMA_MODELS`.

### Repo hygiene

- Untracked `cp_ai_output.json` / `qp_ai_output.json` (repo root; local files
  kept) and added `*_ai_output.json` to `.gitignore` — they're regenerated
  debug output from `modules/cp/test_cp_ai.py` / `modules/qp/test_qp_ai.py`
  and were changing on every local test run.

## Explicitly out of scope (not touched)

- **All frontend changes** — including the Download button (§1.4/§2.7) and
  Delete-assessment wiring (§1.5), both root-caused and ready to fix, plus
  the smaller frontend cleanups (§2.6/§3.2 dead imports, §10.3 `any` typing,
  §10.4 modal reset-on-cancel). Deferred to a future frontend-focused pass.
- **Full frontend↔backend integration** (§2.1, §5.1, §7) — mock
  `DataProvider` → real API, slug↔UUID lookup endpoints, field-name
  reconciliation, loading/error states. Its own project.
- **Hardcoded chart/table data** (§2.2, §2.3, §10.1, §10.2) — not worth fixing
  before the integration above exists.
- **`parent_question_id`** (§2.4) — blocked on the QP pipeline not exposing
  hierarchy.
- **Legacy `/attainment` & `/extract` routes vs. `/api/v1/`** (§2.5, §3.6,
  §4.1) — deprecate-vs-keep is a product decision, not a cleanup no-brainer.
- **Duplicate `llm_client.py`** (§4.3) — safe mechanical dedup, flagged as an
  easy follow-up if wanted.
- **N+1/eager-loading low-severity items & slug-lookup endpoint gap**
  (§11.1, §11.2, §11.4, §11.5) — low severity or entangled with the
  integration project above.

## Verification performed

- `py_compile` on every edited file; full `import main` succeeded (no
  circular imports, dependency wiring correct).
- Direct unit tests (no DB/network needed) for: `normalize_strength()`
  against int/float/string/letter/invalid inputs; `_strength_fill()`
  matching both notations; the `all_valid` fix against a simulated failed
  sheet; `require_api_key` in all 4 on/off/right/wrong-header combinations;
  `read_upload_limited()` accepting a small file and rejecting an oversized
  one; `AssessmentUpdate.model_dump(exclude_unset=True)` producing the
  intended partial-update semantics.
- Not run: the full pytest suite (none exists in-repo beyond the ad-hoc
  `test_cp_ai.py`/`test_qp_ai.py` scripts), and no live-DB or live-Ollama
  end-to-end run (sandbox has no network access to Supabase/Ollama).
