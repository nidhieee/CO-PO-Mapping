# AttainX
Automated Course Outcome (CO) and Program Outcome (PO) mapping and attainment calculation system for engineering education accreditation (NBA). It extracts Course Policies and Question Papers via local LLM parsing, normalizes student marks workbooks, and computes multi-tiered attainment matrices with audit-ready Excel reports.

## Prerequisites
- **Python 3.13** (see `backend/.python-version`)
- **Node.js** (v18+ recommended)
- **Ollama** running locally with the `qwen2.5:7b` model (`ollama pull qwen2.5:7b`)
  - *Note:* `OLLAMA_MODELS` can point to another drive (e.g. `setx OLLAMA_MODELS "D:\ollama\models"` or `export OLLAMA_MODELS=/path/to/models`) to save system drive space.

## Quick start

Start Ollama (`ollama serve`), then run `npm run dev` from the repo root. Run `npm run setup` once on a new machine.

```powershell
# Once per machine (repo root)
npm install            # installs the dev runner's one dependency (tree-kill)
npm run setup          # pip install -r backend/requirements.txt + npm install in frontend/
# Create backend/.env from backend/.env.example (DATABASE_URL), then:
cd backend; python -m alembic upgrade head; cd ..

# Every time
ollama serve           # in its own terminal — npm run dev never starts or stops Ollama
npm run dev            # backend on http://127.0.0.1:8000, frontend on http://localhost:3000
```

`npm run dev` checks that Python, `backend/.env`, `frontend/node_modules` and both ports are ready (printing a one-line fix for anything that isn't), warns if Ollama is not reachable, then starts the backend and frontend with `[backend]` / `[frontend]` log prefixes. Ctrl+C (or closing the terminal, or either process exiting) stops both.

Machine-specific settings (Python executable, ports, Ollama URL) go in an optional `.env.dev` in the repo root — see `.env.dev.example`.

### Troubleshooting

- **Port busy** — `npm run dev` prints the PID holding the port and the command to free it, e.g. `taskkill /PID 12345 /T /F`. This usually means an earlier backend or frontend is still running.
- **Ollama shows no models** (`ollama list` is empty, or the backend says the model is not found) — check `OLLAMA_MODELS`. It must point at the folder that holds your models and be set for the terminal that runs `ollama serve`; then run `ollama pull qwen2.5:7b` if the model really is missing.
- **Frontend stuck** (blank page, endless compiling, or a "React Client Manifest" error) — stop `npm run dev`, delete `frontend/.next`, and start again.

## Manual start (Windows)

The two commands `npm run dev` runs, if you need them separately.

### Backend
Open a terminal in the repository root:
```powershell
python -m pip install -r backend/requirements.txt
cd backend
python -m alembic upgrade head
python -m uvicorn main:app --reload --port 8000
```

### Frontend
Open a separate terminal in the repository root:
```powershell
cd frontend
npm install
npm run dev
```

Full docs: [docs/README.md](docs/README.md)
