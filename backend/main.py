from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional

from modules.cp.cp_service import process_cp
from modules.qp.qp_service import process_qp
from modules.marks.marks_service import process_marks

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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
