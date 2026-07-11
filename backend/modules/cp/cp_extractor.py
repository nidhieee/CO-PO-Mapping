import fitz
import pdfplumber
import io


def _extract_from_pdf(content: bytes) -> dict:
    """Extract text and tables from a PDF document."""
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
        pass
            
    return {
        "raw_text": raw_text.strip(),
        "pages": pages,
        "tables": all_tables
    }


def extract_cp(content: bytes, filename: str) -> dict:
    """
    Extract raw text and tables from a Course Plan document.
    
    Supports PDF formats.
    
    Returns:
        {
            "raw_text": "...",
            "pages": [...],
            "tables": [...]
        }
    """
    return _extract_from_pdf(content)
