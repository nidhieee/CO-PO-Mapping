from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional

from extractors.pdf_extractor import extract_pdf_text
from extractors.docx_extractor import extract_docx_text
from extractors.excel_extractor import extract_excel

from parsers.cp_parser import parse_cp
from parsers.qp_parser import parse_qp
from parsers.marks_parser import parse_marks
from validators.cp_validator import validate_cp

app = FastAPI(title="Document Extraction API")

# Setup CORS to allow Next.js frontend to communicate
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def process_cp(content: bytes, filename: str) -> dict:
    extracted_data = extract_docx_text(content) if filename.lower().endswith('.docx') else extract_pdf_text(content)
    parsed_data = parse_cp(extracted_data)
    validation_data = validate_cp(parsed_data)
    
    return {
        "parsed_data": parsed_data,
        "validation": validation_data
    }

def process_qp(content: bytes, filename: str) -> dict:
    text_data = extract_docx_text(content) if filename.lower().endswith('.docx') else extract_pdf_text(content)
    return parse_qp(text_data)

def process_marks(content: bytes, filename: str) -> dict:
    excel_data = extract_excel(content)
    return parse_marks(excel_data)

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
