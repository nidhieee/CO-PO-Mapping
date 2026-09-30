# Environment Setup

This document details the configuration and environment variables required to run both the frontend and backend services locally.

## Design & Architecture

The system relies on a `.env` file located in the `backend/` directory, parsed by `backend/config.py`. The frontend currently has no `.env.local` configuration, as it is fully disconnected.

### Required Backend Variables

- `DATABASE_URL`: The PostgreSQL connection string. 
  - **Current Setup**: Configured to use a Supabase connection string via the `psycopg` driver (e.g., `postgresql+psycopg://...`). It currently uses a Session Pooler connection.
- `OLLAMA_MODELS`: Path to the local directory where Ollama downloads its weights.
  - **Current Setup**: Hardcoded to a machine-specific absolute path (`D:\OllamaModels`) in the `.env` file, which causes local dev friction for new team members.

## Corrections & Bug Fixes

- **Committed Credentials**: A critical security flaw was identified where the `backend/.env` file containing live Supabase database passwords (`Cp@AttainX123`) was committed to version control. This requires immediate credential rotation and `.gitignore` updates.
- **Startup Crash**: If `DATABASE_URL` is omitted, `database.py` crashes the application at import time with a `RuntimeError` before FastAPI can even bind to the port.

## Open Questions / Deferred

- **Frontend Environment**: When the API client is built, the frontend will need a `NEXT_PUBLIC_API_URL` environment variable (typically pointing to `http://127.0.0.1:8000` in development).
- **Absolute Paths**: The `OUTPUT_DIR` for reports is currently a relative path (`output/reports`), which behaves unpredictably if the Uvicorn server is started from outside the `backend/` root directory.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | `config.py` and `.env` structure implemented. |
| 2026-09-05 | Flagged critical security leak of committed `.env` file and machine-specific hardcoded paths. |
