import re


def validate_qp(parsed_qp: dict) -> dict:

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

    for question in questions:

        question_no = question.get(
            "question_no"
        )

        marks = question.get(
            "marks"
        )

        co = question.get(
            "co"
        )

        # Duplicate question check

        if question_no in seen_questions:

            errors.append(
                f"Duplicate question detected: {question_no}"
            )

        seen_questions.add(
            question_no
        )

        # Missing marks

        if marks is None:

            missing_marks += 1

            errors.append(
                f"Marks missing for {question_no}"
            )

        # Missing CO

        if co is None:

            missing_co += 1

            errors.append(
                f"CO missing for {question_no}"
            )

        # Invalid marks

        if marks is not None:

            if marks <= 0:

                errors.append(
                    f"Invalid marks for {question_no}"
                )

        # Invalid CO format

        if co is not None:

            valid_co = re.fullmatch(
                r"CO\d+(,CO\d+)*",
                co
            )

            if not valid_co:

                errors.append(
                    f"Invalid CO format for {question_no}: {co}"
                )

    total_questions = len(
        questions
    )

    score = 100

    score -= (
        missing_marks * 5
    )

    score -= (
        missing_co * 5
    )

    score -= (
        max(
            0,
            len(errors)
            - missing_marks
            - missing_co
        ) * 2
    )

    score = max(
        score,
        0
    )

    return {
        "valid": len(errors) == 0,
        "score": score,
        "errors": errors
    }