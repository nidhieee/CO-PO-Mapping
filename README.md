# AttainX
Automated Course Outcome (CO) and Program Outcome (PO) mapping and attainment calculation system for engineering education accreditation (NBA). It extracts Course Policies and Question Papers via local LLM parsing, normalizes student marks workbooks, and computes multi-tiered attainment matrices with audit-ready Excel reports.

## Prerequisites
- **Python 3.13** (see `backend/.python-version`)
- **Node.js** (v18+ recommended)
- **Ollama** running locally with the `qwen2.5:7b` model (`ollama pull qwen2.5:7b`)
  - *Note:* `OLLAMA_MODELS` can point to another drive (e.g. `setx OLLAMA_MODELS "D:\ollama\models"` or `export OLLAMA_MODELS=/path/to/models`) to save system drive space.

## Setup & Run (Windows)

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
