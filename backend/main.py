import logging

import config  # noqa: F401  (loads the root .env before anything reads os.environ)

from fastapi import APIRouter, Depends, FastAPI, Request, UploadFile, File, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from typing import Optional
from io import BytesIO
from pathlib import Path
import os

from sqlalchemy import exc as sa_exc, text

from auth import current_user
from database import engine
from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks
from modules.attainment.attainment_service import run_attainment
from routes import api_router
from services.errors import (
    AIExtractionError,
    AuthProviderError,
    CalculationFailureError,
    ConfigurationError,
    ConflictError,
    DATABASE_UNAVAILABLE_MESSAGE,
    DatabaseUnavailableError,
    InvalidInputError,
    LLMUnavailableError,
    NotFoundError,
    OwnershipMismatchError,
    ParsingFailureError,
    PasswordChangeRequiredError,
    PayloadTooLargeError,
    RateLimitExceededError,
    ReportGenerationError,
    ServiceError,
    UnsupportedFileTypeError,
)
from services import audit, db_errors, llm_health
from services.file_utils import read_upload_limited

BACKEND_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = str(BACKEND_DIR / "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
REPORT_PATH = os.path.join(OUTPUT_DIR, "Attainment_Report.xlsx")

logger = logging.getLogger("attainx.api")

app = FastAPI(title="Document Extraction API")

# Every /api/v1 route needs a signed-in user (T1.1): a valid Supabase access
# token in `Authorization: Bearer <token>`, else 401. Declared here as well
# as on each route, so a route added later cannot be left open by mistake.
# Only /health/db and /health/llm below are public.
app.include_router(api_router, prefix="/api/v1", dependencies=[Depends(current_user)])


# ── Service-layer error -> HTTP response mapping ────────────────────
# Every persistence-layer route (routes/*.py) raises a services.errors.
# ServiceError subclass instead of an HTTPException directly, so the
# mapping to a status code and a consistent {"error": {...}} body lives
# in exactly one place. No handler here ever includes a stack trace or a
# raw database/library exception message in the response.

_SERVICE_ERROR_STATUS = {
    NotFoundError: 404,
    ConflictError: 409,
    InvalidInputError: 422,
    OwnershipMismatchError: 409,
    UnsupportedFileTypeError: 415,
    ParsingFailureError: 422,
    AIExtractionError: 502,
    AuthProviderError: 502,
    LLMUnavailableError: 503,
    DatabaseUnavailableError: 503,
    ConfigurationError: 503,
    CalculationFailureError: 422,
    ReportGenerationError: 500,
    PayloadTooLargeError: 413,
    PasswordChangeRequiredError: 403,
    RateLimitExceededError: 429,
}


@app.exception_handler(ServiceError)
async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    status_code = _SERVICE_ERROR_STATUS.get(type(exc), 400)
    if status_code >= 500:
        logger.error("%s on %s: %s", type(exc).__name__, request.url.path, exc.message)
    error = {"type": type(exc).__name__, "message": exc.message}
    if exc.details is not None:
        error["details"] = jsonable_encoder(exc.details)
    return JSONResponse(status_code=status_code, content={"error": error})


# The database cannot be reached (connect timeout, dropped connection, no
# pooled connection within pool_timeout): 503 with a message the frontend
# shows next to Retry, instead of a hang or a 500. IntegrityError and other
# statement errors are not caught here.
@app.exception_handler(sa_exc.OperationalError)
@app.exception_handler(sa_exc.InterfaceError)
@app.exception_handler(sa_exc.TimeoutError)
async def database_unavailable_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Database unavailable on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"error": {"type": "DatabaseUnavailableError", "message": DATABASE_UNAVAILABLE_MESSAGE}},
    )


# Any other database error (NEW-23). A column or table the database does
# not have means the migrations were not applied: 500 "Server error" and one
# ERROR naming the command. Everything else: the generic 500. Never the SQL
# or the driver's text.
@app.exception_handler(sa_exc.DBAPIError)
async def database_error_handler(request: Request, exc: sa_exc.DBAPIError) -> JSONResponse:
    if db_errors.is_connection_error(exc):
        return await database_unavailable_handler(request, exc)
    db_errors.log_database_error(logger, exc, request.url.path)
    message = db_errors.SERVER_ERROR_MESSAGE if db_errors.is_schema_error(exc) else "An unexpected error occurred."
    return JSONResponse(status_code=500, content={"error": {"type": "InternalError", "message": message}})


# Once, in the background: is the database behind the code's migrations? (NEW-23)
@app.on_event("startup")
def _schema_check() -> None:
    db_errors.check_schema_version_in_background(logger)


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


# The backend never checks for, starts or stops Ollama at startup (T0.2a):
# it must come up with Ollama stopped. Extraction endpoints check for it
# when they are called — see services/llm_health.py and GET /health/llm.


# Setup CORS to allow Next.js frontend to communicate
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    # Sign-in is a bearer token in the Authorization header, never a cookie,
    # so credentialed CORS is not needed — allow_credentials=True here would
    # be misleading, not protective.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    # Content-Disposition: the marks template's file name (T3.2)
    expose_headers=["X-Request-ID", "Content-Disposition"],
)


@app.middleware("http")
async def catch_unhandled_exceptions_middleware(request: Request, call_next):
    """Inner middleware behind CORSMiddleware that catches any unexpected
    exception and returns a 500 JSONResponse. Because CORSMiddleware is
    outermost, the resulting 500 response receives CORS headers (fixing B-18).

    Also gives every request an id (T1.5): returned in the X-Request-ID
    header and stored on each audit entry the request writes."""
    request_id = audit.new_request_id()
    token = audit.request_id_var.set(request_id)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unexpected exception during request %s (%s)", request.url.path, request_id)
        response = JSONResponse(
            status_code=500,
            content={"error": {"type": "InternalError", "message": "An unexpected error occurred."}},
        )
    finally:
        audit.request_id_var.reset(token)
    response.headers["X-Request-ID"] = str(request_id)
    return response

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


@app.get("/health/llm")
def health_llm():
    """
    Whether extraction can run right now: asks Ollama's /api/tags (3 s
    timeout) if it is up and has the extraction model. Always answers 200;
    read `status`. The app itself does not need Ollama to run.
    """
    state = llm_health.check_llm()
    return {"status": state["status"], "model": state["model"], "model_found": state["model_found"]}


# ── Legacy endpoints (/extract, /attainment, /attainment/report) ────
# Disabled by default (404) to secure the API against unauthenticated,
# blocking LLM calls and local file serving (S-02, S-03, D-16).
# Set ENABLE_LEGACY_ROUTES=true in the root .env to re-enable them.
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
    # Even when switched on, they need a signed-in user (T1.1)
    app.include_router(legacy_router, dependencies=[Depends(current_user)])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)