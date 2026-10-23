import fitz
import pdfplumber
import io
import re
from typing import Optional

# A real course policy or question paper has hundreds of characters a page
# (the test_cp / test_qp files: 463–1,752 on average, the emptiest page 124);
# a scan has none, or a stamped page number. Below this average: no text.
MIN_TEXT_CHARS_PER_PAGE = 30


def pdf_text_problem(content: bytes, min_chars_per_page: int = MIN_TEXT_CHARS_PER_PAGE) -> Optional[str]:
    """Why a PDF cannot be extracted, read before any LLM call (M3.6, B-24):
    "unreadable" (corrupt, no page), "encrypted" (needs a password; a PDF
    with only an owner password opens and is fine) or "no_text" (fewer
    than `min_chars_per_page` non-space characters a page on average: a
    scanned image, no OCR — DEC-75). None when it is fine."""
    try:
        doc = fitz.open(stream=content, filetype="pdf")
    except Exception:
        return "unreadable"
    try:
        if doc.needs_pass:
            return "encrypted"
        if doc.page_count == 0:
            return "unreadable"
        chars = 0
        for page in doc:
            chars += len(re.sub(r"\s+", "", page.get_text() or ""))
        return "no_text" if chars < min_chars_per_page * doc.page_count else None
    except Exception:
        return "unreadable"
    finally:
        doc.close()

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
        pass
            
    return {
        "raw_text": raw_text.strip(),
        "pages": pages,
        "tables": all_tables
    }
