from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from typing import Optional
from io import BytesIO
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

OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)
REPORT_PATH = os.path.join(OUTPUT_DIR, "Attainment_Report.xlsx")

app = FastAPI(title="Document Extraction API")

OLLAMA_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_START_TIMEOUT_SECONDS = 30


def ensure_ollama_running() -> None:
    """Start Ollama if needed and fail fast if it cannot become ready."""
    try:
        response = requests.get(OLLAMA_URL, timeout=5)
        if response.ok:
            return
    except requests.RequestException:
        pass

    try:
        subprocess.Popen(
            ["ollama", "serve"],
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
                return
        except requests.RequestException:
            pass
        time.sleep(1)

    raise RuntimeError(
        "Ollama did not become ready within the timeout. Start it manually or check the installation."
    )


@app.on_event("startup")
def startup_event() -> None:
    ensure_ollama_running()


# Setup CORS to allow Next.js frontend to communicate
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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


@app.post("/extract")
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
        content = await cp_file.read()
        response_data["cp_data"] = process_cp(content, cp_file.filename)

    if qp_file:
        content = await qp_file.read()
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
        content = await marks_file.read()
        response_data["marks_data"] = process_marks(content, marks_file.filename)

    return response_data


@app.post("/attainment")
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

    cp_content = await cp_file.read()
    qp_content = await qp_file.read()
    marks_content = await marks_file.read()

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


from fastapi.responses import FileResponse

@app.get("/attainment/report")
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)