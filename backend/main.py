from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from typing import Optional
from io import BytesIO

from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks
from modules.attainment.attainment_service import run_attainment

app = FastAPI(title="Document Extraction API")

# Setup CORS to allow Next.js frontend to communicate
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
        response_data["qp_data"] = process_qp(content, qp_file.filename)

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

    # Return everything except the binary report_bytes
    return {
        "cp_validation": result["cp_validation"],
        "qp_validation": result["qp_validation"],
        "marks_validation": result["marks_validation"],
        "co_attainment": result["co_attainment"],
    }


@app.post("/attainment/report")
async def download_attainment_report(
    cp_file: UploadFile = File(...),
    qp_file: UploadFile = File(...),
    marks_file: UploadFile = File(...),
):
    """
    Unified attainment workflow: processes CP + QP + Marks,
    generates and returns the Attainment_Report.xlsx workbook.
    """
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

    report_bytes = result["report_bytes"]

    return StreamingResponse(
        BytesIO(report_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": "attachment; filename=Attainment_Report.xlsx"
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
