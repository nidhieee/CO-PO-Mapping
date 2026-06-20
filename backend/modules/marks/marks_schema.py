# TODO: Implement Marks schemas
def validate_marks(parsed_marks):

    score = 100
    issues = []

    for row in parsed_marks:

        if row["marks"] is None:

            score -= 5

            issues.append(
                f"Missing marks for {row['roll_no']}"
            )

        if row["marks"] < 0:

            score -= 10

            issues.append(
                f"Negative marks for {row['roll_no']}"
            )

    return {
        "score": score,
        "issues": issues,
        "valid": score >= 90
    }