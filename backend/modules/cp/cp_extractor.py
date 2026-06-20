import fitz
import pdfplumber
import docx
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
        print(f"pdfplumber error: {e}")
            
    return {
        "raw_text": raw_text.strip(),
        "pages": pages,
        "tables": all_tables
    }


def _extract_from_docx(content: bytes) -> dict:
    """Extract text and tables from a DOCX document."""
    raw_text = ""
    all_tables = []
    try:
        doc = docx.Document(io.BytesIO(content))
        raw_text = "\n".join([para.text for para in doc.paragraphs])
        
        # Extract tables
        tables = []
        for table in doc.tables:
            table_data = []
            for row in table.rows:
                table_data.append([cell.text for cell in row.cells])
            if table_data:
                tables.append(table_data)
                
        if tables:
            all_tables.append({
                "page": 1,  # DOCX doesn't easily expose pages, mock as page 1
                "tables": tables
            })
            
    except Exception as e:
        print(f"docx error: {e}")
        
    return {
        "raw_text": raw_text.strip(),
        "pages": [],
        "tables": all_tables
    }


def extract_cp(content: bytes, filename: str) -> dict:
    """
    Extract raw text and tables from a Course Plan document.
    
    Supports PDF and DOCX formats.
    
    Returns:
        {
            "raw_text": "...",
            "pages": [...],
            "tables": [...]
        }
    """
    if filename.lower().endswith('.docx'):
        return _extract_from_docx(content)
    else:
        return _extract_from_pdf(content)
