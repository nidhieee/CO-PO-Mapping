# Services

API client modules for the FastAPI backend (`backend/main.py`, mounted at `/api/v1`).

- `apiClient.ts` — shared fetch wrapper (JSON GET/POST/PATCH/DELETE, multipart upload, blob download, `ApiError`). Base URL from `NEXT_PUBLIC_API_BASE_URL`. Sends the signed-in user's Supabase access token as `Authorization: Bearer ...` on every request; on 401 it retries once with a refreshed token, then signs out and goes to `/login`. Settings come from the root `.env` (see `.env.example`).
- `session.ts` — the access token, refresh and sign-out used by `apiClient.ts` (wraps `lib/supabase.ts`).
- `me.ts` — `GET /api/v1/me`: the signed-in user's name, email and role.
- `courses.ts`, `classes.ts`, `coursePolicies.ts`, `assessments.ts`, `questions.ts`, `students.ts`, `marksUploads.ts`, `attainment.ts`, `reports.ts` — one module per backend domain, each exporting typed request/response interfaces mirroring the backend's Pydantic schemas and a thin function per endpoint.

`components/providers/DataProvider.tsx` is the main consumer — it fetches courses/classes/assessments on mount and backs its CRUD actions with these services. See `docs/backend-audit-fixes.md` and `docs/backend code needed.md` / `docs/frontend code needed.md` for what's connected vs. still missing.
