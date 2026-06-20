import fitz
import pdfplumber
import io

def extract_pdf_text(content: bytes) -> dict:
    raw_text = ""
    pages = []
    all_tables = []
    
    # Try PyMuPDF for fast text extraction
    try:
        doc = fitz.open(stream=content, filetype="pdf")
        for page in doc:
            text = page.get_text()
            raw_text += text + "\n"
            pages.append(text)
        doc.close()
    except Exception:
        pass
        
    # Use pdfplumber for table extraction (and text fallback)
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page_number, page in enumerate(pdf.pages):
                # Fallback text extraction
                if not raw_text.strip():
                    text = page.extract_text()
                    if text:
                        raw_text += text + "\n"
                        pages.append(text)
                
                # Extract tables
                tables = page.extract_tables()
                if tables:
                    all_tables.append({
                        "page": page_number + 1,
                        "tables": tables
                    })
    except Exception as e:
        print(f"pdfplumber error: {e}")
            
    return {
        "raw_text": raw_text.strip(),
        "pages": pages,
        "tables": all_tables
    }
