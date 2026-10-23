import re


def validate_qp(parsed_qp: dict, validated_cos: list[dict] | None = None) -> dict:

    errors = []

    questions = parsed_qp.get(
        "questions",
        []
    )

    if not questions:

        errors.append(
            "No questions extracted from question paper."
        )

        return {
            "valid": False,
            "score": 0,
            "errors": errors
        }

    seen_questions = set()

    missing_marks = 0
    missing_co = 0
    valid_co_ids = {
        str(co.get("id", "")).strip()
        for co in (validated_cos or [])
        if str(co.get("id", "")).strip()
    }

    # A heading (another item is numbered under it, M3.2) has no marks of its own
    from modules.marks.marks_normalizer import normalize_question_id

    keys = [normalize_question_id(q.get("question_no")) or "" for q in questions]
    headings = {k for k in keys if k and any(o != k and o.startswith(k + "(") for o in keys)}

    for question in questions:

        question_no = question.get(
            "question_no"
        )

        marks = question.get(
            "marks"
        )

        # co_ids is now a list (a question can map to multiple COs),
        # replacing the old single comma-joined "co" string.
        co_ids = question.get(
            "co_ids",
            []
        ) or []

        # Duplicate question check

        if question_no in seen_questions:

            errors.append(
                f"Duplicate question detected: {question_no}"
            )

        seen_questions.add(
            question_no
        )

        # Missing marks

        if marks is None and (normalize_question_id(question_no) or "") not in headings:

            missing_marks += 1

            errors.append(
                f"Marks missing for {question_no}"
            )

        # Missing CO
        # NOTE: an empty co_ids list is not automatically an error the way
        # it would have been before - a genuinely untagged question is
        # expected to have empty co_ids until faculty tag it via the
        # tick-table. This is still surfaced as a warning-level count so
        # callers (e.g. to decide whether a tick-table is needed at all)
        # can see how many questions still need tagging, but it does not
        # by itself indicate a parsing failure.

        if not co_ids and (normalize_question_id(question_no) or "") not in headings:

            missing_co += 1

        # Invalid marks

        if marks is not None:

            if marks <= 0:

                errors.append(
                    f"Invalid marks for {question_no}"
                )

        # Invalid CO format - each id must look like "CO<number>"

        for co_id in co_ids:

            valid_co = re.fullmatch(
                r"CO\d+",
                co_id
            )

            if not valid_co:

                errors.append(
                    f"Invalid CO format for {question_no}: {co_id}"
                )
                continue

            if validated_cos is not None and valid_co_ids and co_id not in valid_co_ids:
                errors.append(
                    f"unknown_co_reference for {question_no}: {co_id}"
                )

    total_questions = len(
        questions
    )

    score = 100

    score -= (
        missing_marks * 5
    )

    # Untagged questions are an expected, faculty-resolvable state, not a
    # parsing defect - scored much more lightly than missing marks, and
    # not added to `errors` (which would mark the whole result invalid).
    score -= (
        missing_co * 1
    )

    non_missing_errors = (
        len(errors)
        - missing_marks
    )

    score -= (
        max(
            0,
            non_missing_errors
        ) * 2
    )

    score = max(
        score,
        0
    )

    return {
        "valid": len(errors) == 0,
        "score": score,
        "errors": errors,
        "questions_needing_co_tagging": missing_co,
        "total_questions": total_questions
    }
