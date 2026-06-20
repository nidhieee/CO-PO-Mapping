import docx
import io

def extract_docx_text(content: bytes) -> dict:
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
                "page": 1, # DOCX doesn't easily expose pages, mock as page 1
                "tables": tables
            })
            
    except Exception as e:
        print(f"docx error: {e}")
        
    return {
        "raw_text": raw_text.strip(),
        "tables": all_tables
    }
