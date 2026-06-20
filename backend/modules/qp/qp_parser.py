import re

def process_question(q_no: str, q_text_raw: str, questions_list: list):
    marks_match = re.search(r"\[(\d+)\]|\((\d+)\)|(\d+)\s*[Mm]arks", q_text_raw)
    marks = 0
    if marks_match:
        marks = int(marks_match.group(1) or marks_match.group(2) or marks_match.group(3))
        q_text_raw = re.sub(r"\[\d+\]|\(\d+\)|\d+\s*[Mm]arks", "", q_text_raw)

    co_match = re.search(r"\[CO\s*(\d+)\]|\(CO\s*(\d+)\)|CO\s*[:\-]?\s*(\d+)|(CO\s*\d+)", q_text_raw, re.IGNORECASE)
    mapped_co = ""
    if co_match:
        if co_match.group(4):
            mapped_co = co_match.group(4).replace(" ", "").upper()
        else:
            mapped_co = "CO" + (co_match.group(1) or co_match.group(2) or co_match.group(3))
        q_text_raw = re.sub(r"\[CO\s*\d+\]|\(CO\s*\d+\)|CO\s*[:\-]?\s*\d+|CO\s*\d+", "", q_text_raw, flags=re.IGNORECASE)

    q_text = q_text_raw.strip()

    questions_list.append({
        "question_no": q_no,
        "question_text": q_text,
        "marks": marks,
        "mapped_co": mapped_co
    })

def parse_qp(extracted_text: dict) -> dict:
    raw_text = extracted_text.get("raw_text", "")
    
    data = {
        "course_code": "",
        "course_name": "",
        "questions": []
    }

    course_code_match = re.search(r"Course\s*Code\s*[:\-]?\s*([A-Za-z0-9]+)", raw_text, re.IGNORECASE)
    course_title_match = re.search(r"Course\s*(?:Title|Name)\s*[:\-]?\s*([^\n]+)", raw_text, re.IGNORECASE)
    
    if course_code_match:
        data["course_code"] = course_code_match.group(1).strip()
    if course_title_match:
        data["course_name"] = course_title_match.group(1).strip()

    question_pattern = re.compile(
        r"(?:^|\n)\s*(?:Q(?:uestion)?\s*)?(\d+)[.)]?\s*(?:\(?([a-z])\)?(?:[.)]\s*)?)?\s*(.*?)(?=(?:\n\s*(?:Q(?:uestion)?\s*)?\d+[.)])|\\Z)", 
        re.IGNORECASE | re.DOTALL
    )

    matches = question_pattern.finditer(raw_text)
    
    for match in matches:
        main_no = match.group(1).strip()
        sub_no = match.group(2)
        q_text_raw = match.group(3).strip()
        
        q_no = f"{main_no}{sub_no}" if sub_no else main_no
        
        if not sub_no:
            sub_matches = list(re.finditer(r"(?:^|\n)\s*\(([a-z])\)|([a-z])\.\s+", q_text_raw))
            if sub_matches:
                for i, smatch in enumerate(sub_matches):
                    sub = smatch.group(1) or smatch.group(2)
                    start_idx = smatch.end()
                    end_idx = sub_matches[i+1].start() if i + 1 < len(sub_matches) else len(q_text_raw)
                    sub_q_text = q_text_raw[start_idx:end_idx].strip()
                    
                    if sub_q_text:
                        process_question(f"{main_no}{sub}", sub_q_text, data["questions"])
                continue
        
        if q_text_raw:
            process_question(q_no, q_text_raw, data["questions"])

    return data
