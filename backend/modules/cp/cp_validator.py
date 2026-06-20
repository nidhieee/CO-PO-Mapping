def validate_cp(parsed_cp: dict) -> dict:
    score = 100
    errors = []
    
    course_code = parsed_cp.get("course_code")
    if not course_code:
        errors.append("missing_course_code")
        score -= 20
        
    course_name = parsed_cp.get("course_name")
    if not course_name:
        errors.append("missing_course_name")
        score -= 20
        
    course_outcomes = parsed_cp.get("course_outcomes", [])
    if not course_outcomes:
        errors.append("missing_cos")
        score -= 25
        
    program_outcomes = parsed_cp.get("program_outcomes", [])
    if not program_outcomes:
        errors.append("missing_pos")
        score -= 25
        
    co_po_mapping = parsed_cp.get("co_po_mapping")
    if not co_po_mapping:
        errors.append("missing_mapping")
        score -= 25
    else:
        co_ids = {co.get("co_id") for co in course_outcomes if co.get("co_id")}
        po_ids = {po.get("po_id") for po in program_outcomes if po.get("po_id")}
        
        # Rule 6: Every extracted CO must have a mapping
        has_incomplete = False
        for co_id in co_ids:
            if co_id not in co_po_mapping:
                has_incomplete = True
                
        if has_incomplete:
            errors.append("incomplete_mapping")
            score -= 20
            
        # Rule 7: Every mapped CO must exist in course_outcomes
        has_invalid_co = False
        for mapped_co in co_po_mapping.keys():
            if mapped_co not in co_ids:
                has_invalid_co = True
                
        if has_invalid_co:
            errors.append("invalid_co_reference")
            score -= 15
            
        # Rule 8: Every mapped PO must exist in program_outcomes
        has_invalid_po = False
        for mapping in co_po_mapping.values():
            if isinstance(mapping, dict):
                for mapped_po in mapping.keys():
                    if mapped_po not in po_ids:
                        has_invalid_po = True
                        
        if has_invalid_po:
            errors.append("invalid_po_reference")
            score -= 15
            
    score = max(score, 0)
    
    return {
        "valid": len(errors) == 0,
        "score": score,
        "errors": errors
    }
