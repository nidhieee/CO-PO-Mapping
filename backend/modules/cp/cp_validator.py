def validate_cp(parsed_cp: dict) -> dict:
    """
    Validates output from parse_cp_ai(), whose shape is:
        {
            "metadata": {"course_code": ..., "course_name": ..., ...},
            "course_outcomes": [{"id": "CO1", "description": ...}, ...],
            "program_outcomes": [{"id": "PO1", "description": ...}, ...],
            "program_specific_outcomes": [{"id": "PSO1", ...}, ...],
            "co_po_mapping": {"CO1": {"PO1": 3, ...}, ...}
        }
    """
    score = 100
    errors = []

    metadata = parsed_cp.get("metadata", {}) or {}

    course_code = metadata.get("course_code")
    if not course_code:
        errors.append("missing_course_code")
        score -= 20

    course_name = metadata.get("course_name")
    if not course_name:
        errors.append("missing_course_name")
        score -= 20

    course_outcomes = parsed_cp.get("course_outcomes", [])
    if not course_outcomes:
        errors.append("missing_cos")
        score -= 25

    program_outcomes = parsed_cp.get("program_outcomes", [])
    program_specific_outcomes = parsed_cp.get("program_specific_outcomes", [])
    if not program_outcomes:
        errors.append("missing_pos")
        score -= 25

    assessment_scheme = parsed_cp.get("assessment_scheme", [])
    if not assessment_scheme:
        errors.append("missing_assessment_scheme")
        score -= 20

    co_po_mapping = parsed_cp.get("co_po_mapping")
    if not co_po_mapping:
        errors.append("missing_mapping")
        score -= 25
    else:
        co_ids = {co.get("id") for co in course_outcomes if co.get("id")}
        # PSOs can legitimately appear as mapping targets alongside POs,
        # so both are valid targets for the "invalid_po_reference" check.
        po_ids = {po.get("id") for po in program_outcomes if po.get("id")}
        po_ids |= {pso.get("id") for pso in program_specific_outcomes if pso.get("id")}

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

        # Rule 8: Every mapped PO/PSO must exist in program_outcomes/program_specific_outcomes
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
