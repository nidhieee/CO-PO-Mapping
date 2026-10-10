# Services

API client modules for the FastAPI backend (`backend/main.py`, mounted at `/api/v1`).

- `apiClient.ts` — shared fetch wrapper (JSON GET/POST/PATCH/DELETE, multipart upload, blob download, `ApiError`). Base URL from `NEXT_PUBLIC_API_BASE_URL`; optional `NEXT_PUBLIC_API_KEY` sent as `X-API-Key` if the backend's opt-in gate is enabled. See `frontend/.env.local.example`.
- `courses.ts`, `classes.ts`, `coursePolicies.ts`, `assessments.ts`, `questions.ts`, `students.ts`, `marksUploads.ts`, `attainment.ts`, `reports.ts` — one module per backend domain, each exporting typed request/response interfaces mirroring the backend's Pydantic schemas and a thin function per endpoint.

`components/providers/DataProvider.tsx` is the main consumer — it fetches courses/classes/assessments on mount and backs its CRUD actions with these services. See `docs/backend-audit-fixes.md` and `docs/backend code needed.md` / `docs/frontend code needed.md` for what's connected vs. still missing.
