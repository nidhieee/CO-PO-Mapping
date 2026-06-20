import re
import json

def normalize_table(table):
    """
    Normalizes a table by trimming whitespace, merging split rows,
    and removing completely empty columns or rows.
    """
    if not table:
        return []
    
    normalized = []
    for row in table:
        if not row:
            continue
        
        # Clean each cell
        cleaned_row = []
        is_empty_row = True
        for cell in row:
            val = str(cell).strip() if cell is not None else ""
            cleaned_row.append(val)
            if val:
                is_empty_row = False
                
        if not is_empty_row:
            normalized.append(cleaned_row)
            
    return normalized

def parse_co_po_mapping_from_table(table_data):
    table_data = normalize_table(table_data)
    if not table_data or len(table_data) < 2:
        return None
    
    # Try to find the header row containing POs
    header_idx = -1
    po_cols = {}
    for r_idx, row in enumerate(table_data):
        found_pos = False
        for c_idx, cell in enumerate(row):
            cell_upper = cell.upper()
            match = re.search(r'(PO\s*\d+)', cell_upper)
            if match:
                po_cols[match.group(1).replace(" ", "")] = c_idx
                found_pos = True
        if found_pos:
            header_idx = r_idx
            break
            
    if header_idx == -1 or not po_cols:
        return None
        
    mapping = {}
    # Iterate through rows after header and find COs
    for row in table_data[header_idx + 1:]:
        if not row: continue
        
        # Search the row for a cell that explicitly says COX or CO-X
        co_id = None
        for cell in row:
            co_match = re.search(r'(CO\s*[-]?\s*(\d+))', cell.upper())
            if co_match:
                # Normalize to CO1, CO2, etc.
                co_id = "CO" + co_match.group(2)
                break
                
        if co_id:
            co_mapping = {}
            for po_id, idx in po_cols.items():
                if idx < len(row):
                    val = row[idx].strip()
                    # only numeric values 1-3
                    num_match = re.search(r'^([1-3])$', val)
                    if num_match:
                        co_mapping[po_id] = int(num_match.group(1))
            if co_mapping:
                mapping[co_id] = co_mapping
                
    return mapping if mapping else None

def clean_multiline_text(text: str) -> str:
    text = text.replace("\n", " ").strip()
    text = re.sub(r'\s+', ' ', text)
    return text

def parse_cp(extracted_data: dict) -> dict:
    raw_text = extracted_data.get("raw_text", "")
    pages_tables = extracted_data.get("tables", [])
    
    # Debug logging
    print("TABLES FOUND:")
    print(json.dumps(pages_tables, indent=2))
    
    data = {
        "course_code": "",
        "course_name": "",
        "course_outcomes": [],
        "program_outcomes": [],
        "co_po_mapping": {}
    }
    
    # Extract Course Code
    course_code_match = re.search(r"Course\s*Code\s*[:\-]?\s*([A-Za-z0-9]+)", raw_text, re.IGNORECASE)
    if not course_code_match:
         course_code_match = re.search(r"\(([A-Z0-9]{7,12})\)", raw_text)
         
    if course_code_match:
        data["course_code"] = course_code_match.group(1).strip()
        
    # Extract Course Name strictly before code references
    course_title_match = re.search(r"Course\s*(?:Title|Name)\s*[:\-]?\s*([^\n]+)", raw_text, re.IGNORECASE)
    if course_title_match:
        raw_name = course_title_match.group(1).strip()
        # Drop (Code): prefix if present
        clean_name = re.sub(r"^\s*\(Code\)\s*:\s*", "", raw_name, flags=re.IGNORECASE)
        # Drop everything after the first parenthesis (DM) or dash
        clean_name = re.split(r"\(|–|-", clean_name)[0].strip()
        data["course_name"] = clean_name
        
    # Section-based extraction for Course Outcomes
    co_section = ""
    co_section_match = re.search(r"2\.1\s*Course\s*Outcomes(.*?)2\.2\s*Program\s*Outcomes", raw_text, re.IGNORECASE | re.DOTALL)
    if co_section_match:
        co_section = co_section_match.group(1)
        
    co_pattern = re.compile(r"(CO\s*\d+)[:.\-]?\s*(.*?)(?=(?:CO\s*\d+[:.\-]?)|(?:$))", re.IGNORECASE | re.DOTALL)
    co_matches = co_pattern.finditer(co_section)
    seen_cos = set()
    for match in co_matches:
        co_id = match.group(1).replace(" ", "").upper()
        if co_id not in seen_cos:
            desc = clean_multiline_text(match.group(2))
            # Remove trailing section numbering (e.g., 2.1.2) or trailing list markers (e.g., 2., 3.)
            desc = re.sub(r'(?:\s+\d+\.\d+\.\d+\s*|\s+\d+\.\s*)$', '', desc).strip()
            
            if len(desc) > 10:
                data["course_outcomes"].append({
                    "co_id": co_id,
                    "description": desc
                })
                seen_cos.add(co_id)

    # Section-based extraction for Program Outcomes
    po_section = ""
    po_section_match = re.search(r"2\.2\s*Program\s*Outcomes(.*?)(?:CO[-]?PO\s*Mapping|Semester\s*No:)", raw_text, re.IGNORECASE | re.DOTALL)
    if po_section_match:
        po_section = po_section_match.group(1)
    else:
        # Fallback if section end not explicitly found
        po_section_match = re.search(r"2\.2\s*Program\s*Outcomes(.*)", raw_text, re.IGNORECASE | re.DOTALL)
        if po_section_match:
            po_section = po_section_match.group(1)

    po_pattern = re.compile(r"(PO\s*\d+)[:.\-]?\s*(.*?)(?=(?:PO\s*\d+[:.\-]?)|(?:PSO\s*\d+[:.\-]?)|(?:$))", re.IGNORECASE | re.DOTALL)
    po_matches = po_pattern.finditer(po_section)
    seen_pos = set()
    for match in po_matches:
        po_id = match.group(1).replace(" ", "").upper()
        if po_id not in seen_pos:
            desc = clean_multiline_text(match.group(2))
            # Remove trailing list markers (e.g., 2., 3., 4.)
            desc = re.sub(r'(?:\s+\d+\.\d+\.\d+\s*|\s+\d+\.\s*)$', '', desc).strip()
            
            if len(desc) > 10:
                data["program_outcomes"].append({
                    "po_id": po_id,
                    "description": desc
                })
                seen_pos.add(po_id)

                
    # Parse tables for CO-PO mapping
    for page in pages_tables:
        for table in page.get("tables", []):
            mapping = parse_co_po_mapping_from_table(table)
            if mapping:
                for co, pos in mapping.items():
                    if co not in data["co_po_mapping"]:
                        data["co_po_mapping"][co] = {}
                    data["co_po_mapping"][co].update(pos)

    return data

