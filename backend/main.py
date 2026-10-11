import logging

from fastapi import APIRouter, Depends, FastAPI, Header, Request, UploadFile, File, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from typing import Optional
from io import BytesIO
from pathlib import Path
import hmac
import os
import subprocess
import time

import requests
from sqlalchemy import text

from database import engine
from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks
from modules.attainment.attainment_service import run_attainment
from routes import api_router
from services.errors import (
    AIExtractionError,
    CalculationFailureError,
    ConflictError,
    NotFoundError,
    OwnershipMismatchError,
    ParsingFailureError,
    PayloadTooLargeError,
    ReportGenerationError,
    ServiceError,
    UnsupportedFileTypeError,
)
from services.file_utils import read_upload_limited

BACKEND_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = str(BACKEND_DIR / "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
REPORT_PATH = os.path.join(OUTPUT_DIR, "Attainment_Report.xlsx")

logger = logging.getLogger("attainx.api")

app = FastAPI(title="Document Extraction API")

# Optional API-key gate for the persistent-domain API (/api/v1/*). Unset by
# default so local development behaves exactly as before; set API_KEY in
# backend/.env before ever exposing this beyond localhost, and every
# /api/v1 request must then send a matching X-API-Key header.
API_KEY = os.environ.get("API_KEY")


async def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    if API_KEY:
        if not x_api_key or not hmac.compare_digest(x_api_key, API_KEY):
            raise HTTPException(status_code=401, detail="Missing or invalid API key.")


app.include_router(api_router, prefix="/api/v1", dependencies=[Depends(require_api_key)])


# ── Service-layer error -> HTTP response mapping ────────────────────
# Every persistence-layer route (routes/*.py) raises a services.errors.
# ServiceError subclass instead of an HTTPException directly, so the
# mapping to a status code and a consistent {"error": {...}} body lives
# in exactly one place. No handler here ever includes a stack trace or a
# raw database/library exception message in the response.

_SERVICE_ERROR_STATUS = {
    NotFoundError: 404,
    ConflictError: 409,
    OwnershipMismatchError: 409,
    UnsupportedFileTypeError: 415,
    ParsingFailureError: 422,
    AIExtractionError: 502,
    CalculationFailureError: 422,
    ReportGenerationError: 500,
    PayloadTooLargeError: 413,
}


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    status_code = _SERVICE_ERROR_STATUS.get(type(exc), 400)
    if status_code >= 500:
        logger.error("%s on %s: %s", type(exc).__name__, request.url.path, exc.message)
    return JSONResponse(
        status_code=status_code,
        content={"error": {"type": type(exc).__name__, "message": exc.message}},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"type": "HTTPException", "message": message}},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # A custom validator's exception object sits in each error's "ctx" and
    # is not JSON serializable; keep the details but as plain strings.
    errors = [
        {**error, "ctx": {key: str(value) for key, value in error["ctx"].items()}}
        if isinstance(error.get("ctx"), dict) else error
        for error in exc.errors()
    ]
    first_error = errors[0] if errors else {}
    loc = first_error.get("loc", [])
    field_name = str(loc[-1]) if loc else None
    # Pydantic prefixes a validator's own message with "Value error, "
    msg = first_error.get("msg", "Validation error").removeprefix("Value error, ")
    message = f"Invalid {field_name}: {msg}" if field_name else msg

    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "type": "ValidationError",
                "message": message,
                "field": field_name,
                "details": errors,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"type": "InternalError", "message": "An unexpected error occurred."}},
    )


OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip('/')
OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/tags"
OLLAMA_START_TIMEOUT_SECONDS = 30

def _verify_model_exists(tags_data: dict) -> None:
    model_name = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
    models = [m.get("name") for m in tags_data.get("models", [])]
    has_model = any(m == model_name or m.startswith(model_name + ":") for m in models)
    if not has_model:
        raise RuntimeError(f"Model '{model_name}' not found in local Ollama. Please run: ollama pull {model_name}")

def ensure_ollama_running() -> None:
    """Start Ollama if needed and fail fast if it cannot become ready."""
    try:
        response = requests.get(OLLAMA_URL, timeout=5)
        if response.ok:
            _verify_model_exists(response.json())
            return
    except requests.RequestException:
        pass

    try:
        ollama_env = os.environ.copy()
        if "OLLAMA_MODELS" in os.environ:
            ollama_env["OLLAMA_MODELS"] = os.environ["OLLAMA_MODELS"]

        subprocess.Popen(
            ["ollama", "serve"],
            env=ollama_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Could not find the 'ollama' executable on PATH.") from exc

    deadline = time.time() + OLLAMA_START_TIMEOUT_SECONDS
    while time.time() < deadline:
        try:
            response = requests.get(OLLAMA_URL, timeout=2)
            if response.ok:
                _verify_model_exists(response.json())
                return
        except requests.RequestException:
            pass
        time.sleep(1)

    raise RuntimeError(
        "Ollama did not become ready within the timeout. Start it manually with "
        "`ollama serve`, make sure the model is pulled (`ollama pull qwen2.5:7b`), "
        "and check that OLLAMA_MODELS in backend/.env points to a valid models directory."
    )


@app.on_event("startup")
def startup_event() -> None:
    ensure_ollama_running()


# Setup CORS to allow Next.js frontend to communicate
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    # No cookie/session-based auth is used anywhere in this API (only the
    # optional X-API-Key header, which doesn't require credentialed CORS) —
    # allow_credentials=True here would be misleading, not protective.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def catch_unhandled_exceptions_middleware(request: Request, call_next):
    """Inner middleware behind CORSMiddleware that catches any unexpected
    exception and returns a 500 JSONResponse. Because CORSMiddleware is
    outermost, the resulting 500 response receives CORS headers (fixing B-18)."""
    try:
        return await call_next(request)
    except Exception as exc:
        logger.exception("Unexpected exception during request %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={"error": {"type": "InternalError", "message": "An unexpected error occurred."}},
        )

@app.get("/health/db")
async def health_db():
    """
    Minimal database connectivity check. Verifies the database is
    reachable without exposing connection details or secrets.
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")


# ── Legacy endpoints (/extract, /attainment, /attainment/report) ────
# Disabled by default (404) to secure the API against unauthenticated,
# blocking LLM calls and local file serving (S-02, S-03, D-16).
# Set ENABLE_LEGACY_ROUTES=true in backend/.env to re-enable them.
legacy_router = APIRouter()


@legacy_router.post("/extract")
async def extract_documents(
    cp_file: Optional[UploadFile] = File(None),
    qp_file: Optional[UploadFile] = File(None),
    marks_file: Optional[UploadFile] = File(None)
):
    """
    Accepts Course Plan (CP), Question Paper (QP), and Marks Excel files.
    Returns the structured extracted data.
    """
    if cp_file and not cp_file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed for Course Policy.")
    if qp_file and not qp_file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed for Question Paper.")
    if marks_file and not (marks_file.filename.lower().endswith('.xlsx') or marks_file.filename.lower().endswith('.xls')):
        raise HTTPException(status_code=400, detail="Only Excel (.xlsx or .xls) files are allowed for Student Marks.")

    response_data = {
        "cp_data": None,
        "qp_data": None,
        "marks_data": None
    }

    if cp_file:
        content = await read_upload_limited(cp_file)
        response_data["cp_data"] = process_cp(content, cp_file.filename)

    if qp_file:
        content = await read_upload_limited(qp_file)
        validated_cos = []
        if cp_file:
            cp_result = response_data.get("cp_data") or {}
            parsed_cp = cp_result.get("parsed_data", {})
            validated_cos = [
                {"id": co.get("id", ""), "description": co.get("description", "")}
                for co in parsed_cp.get("course_outcomes", [])
                if co.get("id")
            ]
        response_data["qp_data"] = process_qp(content, qp_file.filename, validated_cos=validated_cos)

    if marks_file:
        content = await read_upload_limited(marks_file)
        response_data["marks_data"] = process_marks(content, marks_file.filename)

    return response_data


@legacy_router.post("/attainment")
async def find_attainment(
    cp_file: UploadFile = File(...),
    qp_file: UploadFile = File(...),
    marks_file: UploadFile = File(...),
):
    """
    Unified attainment workflow: processes CP + QP + Marks,
    computes CO attainment, returns validation statuses and attainment data.
    """
    if not cp_file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed for Course Policy.")
    if not qp_file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed for Question Paper.")
    if not (marks_file.filename.lower().endswith('.xlsx') or marks_file.filename.lower().endswith('.xls')):
        raise HTTPException(status_code=400, detail="Only Excel (.xlsx or .xls) files are allowed for Student Marks.")

    cp_content = await read_upload_limited(cp_file)
    qp_content = await read_upload_limited(qp_file)
    marks_content = await read_upload_limited(marks_file)

    result = run_attainment(
        cp_content=cp_content,
        cp_filename=cp_file.filename,
        qp_content=qp_content,
        qp_filename=qp_file.filename,
        marks_content=marks_content,
        marks_filename=marks_file.filename,
    )

    # Save the generated report to disk
    with open(REPORT_PATH, "wb") as f:
        f.write(result["report_bytes"])

    # Return everything except the binary report_bytes
    return {
        "cp_validation": result["cp_validation"],
        "qp_validation": result["qp_validation"],
        "marks_validation": result["marks_validation"],
        "question_attainment": result.get("question_attainment", []),
        "co_attainment": result["co_attainment"],
    }


@legacy_router.get("/attainment/report")
async def download_attainment_report():
    """
    Serves the Attainment_Report.xlsx that was generated by the /attainment endpoint.
    """
    if not os.path.exists(REPORT_PATH):
        raise HTTPException(status_code=404, detail="Report not found. Please run Find Attainment first.")

    return FileResponse(
        path=REPORT_PATH,
        filename="Attainment_Report.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


if os.environ.get("ENABLE_LEGACY_ROUTES", "").strip().lower() in ("true", "1", "yes"):
    app.include_router(legacy_router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)