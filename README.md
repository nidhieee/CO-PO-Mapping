# AttainX
Automated Course Outcome (CO) and Program Outcome (PO) mapping and attainment calculation system for engineering education accreditation (NBA). It extracts Course Policies and Question Papers via local LLM parsing, normalizes student marks workbooks, and computes multi-tiered attainment matrices with audit-ready Excel reports.

## Prerequisites
- **Python 3.13** (see `backend/.python-version`)
- **Node.js** (v18+ recommended)
- **Ollama** installed with the `qwen2.5:7b` model (`ollama pull qwen2.5:7b`) — needed only for Course Policy / Question Paper extraction
  - *Note:* `OLLAMA_MODELS` can point to another drive (e.g. `setx OLLAMA_MODELS "D:\ollama\models"` or `export OLLAMA_MODELS=/path/to/models`) to save system drive space.

## Quick start

Run `npm run dev` from the repo root. Run `npm run setup` once on a new machine.

Ollama is optional to start the app; start it yourself (`ollama serve`) only when you need extraction. Without it everything else works, and an extraction answers "AI service is not running. Start Ollama (ollama serve) and try again." with a Retry button.

```powershell
# Once per machine (repo root)
npm install            # installs the dev runner's one dependency (tree-kill)
npm run setup          # pip install -r backend/requirements.txt + npm install in frontend/ + creates .env from .env.example
# Open .env in the repo root and fill it in (DATABASE_URL and the Supabase values at least), then:
cd backend; python -m alembic upgrade head; cd ..
# Dev only: create the five test logins (needs SUPABASE_SERVICE_ROLE_KEY and DEV_SEED_PASSWORD in .env)
cd backend; python scripts/seed_users.py; cd ..

# Every time
npm run dev            # backend on http://127.0.0.1:8000, extraction worker, frontend on http://localhost:3000
ollama serve           # optional, in its own terminal — only when you need extraction
```

`npm run dev` checks that Python, the root `.env`, `frontend/node_modules` and both ports are ready (printing a one-line fix for anything that isn't), then starts the backend, the extraction worker and the frontend with `[backend]` / `[worker]` / `[frontend]` log prefixes. Ctrl+C (or closing the terminal, or any of the three exiting) stops all three. The worker runs Course Policy and Question Paper extractions in the background, one at a time; uploads stay "Queued" while it is not running.

You sign in at http://localhost:3000/login with a Supabase account. Teachers see only their own courses; an admin sees all. Setup and roles: [docs/setup-and-architecture.md](docs/setup-and-architecture.md) §2.8.

**One env file.** Every setting for the backend, the frontend and the dev scripts is in `.env` in the repo root (gitignored). `.env.example` is the committed template and explains each variable. Only `NEXT_PUBLIC_*` variables reach the browser. `OLLAMA_MODELS` is not in it: set it in Windows with `setx`.

### Troubleshooting

- **Port busy** — `npm run dev` prints the PID holding the port and the command to free it, e.g. `taskkill /PID 12345 /T /F`. This usually means an earlier backend or frontend is still running.
- **"AI service is not running"** when extracting — start Ollama (`ollama serve`) and press Retry. `GET http://127.0.0.1:8000/health/llm` shows whether the backend can see Ollama and the model.
- **Ollama shows no models** (`ollama list` is empty, or an extraction says "Model … not found in Ollama") — check `OLLAMA_MODELS`. It must point at the folder that holds your models and be set for the terminal that runs `ollama serve`; then run `ollama pull qwen2.5:7b` if the model really is missing.
- **Frontend stuck** (blank page, endless compiling, or a "React Client Manifest" error) — stop `npm run dev`, delete `frontend/.next`, and start again.
- **Login returns 401** (sign-in works, then `GET /api/v1/me` gives 401 and you are back on `/login`) — the backend log names the reason (`401 GET /api/v1/me: …`). Check: one root `.env` only (no `frontend/.env.local`, DEC-38); `SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_URL` point at the same Supabase project; `backend/requirements.txt` installed into the Python `npm run dev` uses (`PYTHON` in `.env`, else `python`); the PC clock is in sync (Settings → Time → Sync now) — the backend allows 60 s of clock difference (NEW-10).

## Manual start (Windows)

The three commands `npm run dev` runs, if you need them separately.

### Backend
Open a terminal in the repository root:
```powershell
python -m pip install -r backend/requirements.txt
cd backend
python -m alembic upgrade head
python -m uvicorn main:app --reload --port 8000
```

### Worker
Open a separate terminal in the repository root:
```powershell
cd backend
python -m worker
```

### Frontend
Open a separate terminal in the repository root:
```powershell
cd frontend
npm install
npm run dev
```

Full docs: [docs/README.md](docs/README.md)
