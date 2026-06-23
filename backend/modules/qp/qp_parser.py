import re


def parse_qp(extracted_text: dict) -> dict:

    raw_text = extracted_text.get(
        "raw_text",
        ""
    )

    data = {
        "course_code": "",
        "course_name": "",
        "questions": []
    }

    # ----------------------------------
    # Course Name
    # ----------------------------------

    course_match = re.search(
        r"Subject:\s*(.+)",
        raw_text,
        re.IGNORECASE
    )

    if course_match:

        data["course_name"] = (
            course_match.group(1)
            .strip()
        )

    # ----------------------------------
    # Tracking Variables
    # ----------------------------------

    current_q = None
    current_sub = None
    current_subsub = None

    seen_questions = set()

    lines = [
        line.strip()
        for line in raw_text.splitlines()
        if line.strip()
    ]

    # ----------------------------------
    # Main Parsing Loop
    # ----------------------------------

    for line in lines:

        # ----------------------------------
        # Q1.) / Q2.) / Q3.)
        # ----------------------------------

        q_match = re.match(
            r"Q(\d+)",
            line,
            re.IGNORECASE
        )

        if q_match:

            current_q = (
                q_match.group(1)
            )

            current_sub = None
            current_subsub = None

            continue

        # ----------------------------------
        # a.) b.) c.)
        # ----------------------------------

        sub_match = re.match(
            r"^([a-h])(?:\.\)|\)|\.)",
            line,
            re.IGNORECASE
        )

        if sub_match:

            if not line.lower().startswith(
                (
                    "i)",
                    "ii)",
                    "iii)",
                    "iv)",
                    "v)"
                )
            ):

                current_sub = (
                    sub_match.group(1)
                    .lower()
                )

                current_subsub = None

                continue

        # ----------------------------------
        # i) ii) iii) iv)
        # ----------------------------------

        roman_match = re.match(
            r"^(i{1,3}|iv|v)\)",
            line,
            re.IGNORECASE
        )

        if roman_match:

            current_subsub = (
                roman_match.group(1)
                .lower()
            )

            continue

        # ----------------------------------
        # CO + Marks
        # Example:
        # CO-1,BL-3[0.5]
        # CO-2, BL-1 [1]
        # ----------------------------------

        co_match = re.search(
            r"CO[-\s]*(\d+).*?\[\s*(\d+(?:\.\d+)?)\s*\]",
            line,
            re.IGNORECASE
        )

        if not co_match:
            continue

        co = (
            "CO"
            + co_match.group(1)
        )

        marks = float(
            co_match.group(2)
        )

        # ----------------------------------
        # Build Question Number
        # ----------------------------------

        if (
            current_q
            and current_sub
            and current_subsub
        ):

            q_no = (
                f"Q{current_q}"
                f"({current_sub})"
                f"({current_subsub})"
            )

        elif (
            current_q
            and current_sub
        ):

            q_no = (
                f"Q{current_q}"
                f"({current_sub})"
            )

        elif current_q:

            q_no = (
                f"Q{current_q}"
            )

        else:

            continue

        # ----------------------------------
        # Duplicate Protection
        # ----------------------------------

        if q_no in seen_questions:
            continue

        seen_questions.add(
            q_no
        )

        data["questions"].append(
            {
                "question_no": q_no,
                "marks": marks,
                "co": co
            }
        )

    return data