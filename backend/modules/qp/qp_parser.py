import re


# ==========================================================
# HELPERS
# ==========================================================

def extract_marks(text: str):

    matches = re.findall(
        r"\[(\d+)\]|\((\d+)\)|(\d+)\s*[Mm]arks",
        text,
        re.IGNORECASE
    )

    values = []

    for match in matches:

        for value in match:

            if value:
                values.append(
                    int(value)
                )

    if not values:
        return None

    return max(values)


def extract_co(text: str):

    co_match = re.search(
        r"CO\s*[-:]?\s*([\d,\s]+)",
        text,
        re.IGNORECASE
    )

    if not co_match:
        return None

    co_numbers = re.findall(
        r"\d+",
        co_match.group(1)
    )

    if not co_numbers:
        return None

    if len(co_numbers) == 1:
        return f"CO{co_numbers[0]}"

    return ",".join(
        [f"CO{x}" for x in co_numbers]
    )


def add_question(
    questions: list,
    question_no: str,
    text_block: str
):

    marks = extract_marks(
        text_block
    )

    co = extract_co(
        text_block
    )

    questions.append(
        {
            "question_no": question_no,
            "marks": marks,
            "co": co
        }
    )


# ==========================================================
# MAIN PARSER
# ==========================================================

def parse_qp(extracted_text: dict) -> dict:

    raw_text = extracted_text.get(
        "raw_text",
        ""
    )

    raw_text = (
        raw_text
        .replace("Ql(", "Q1(")
        .replace("QI(", "Q1(")
    )

    data = {
        "course_code": "",
        "course_name": "",
        "questions": []
    }

    # ======================================================
    # COURSE INFO
    # ======================================================

    course_code_match = re.search(
        r"Course\s*Code\s*[:\-]?\s*([A-Za-z0-9\-]+)",
        raw_text,
        re.IGNORECASE
    )

    if course_code_match:

        data["course_code"] = (
            course_code_match.group(1)
            .strip()
        )

    course_name_match = re.search(
        r"Course\s*(?:Title|Name)\s*[:\-]?\s*([^\n]+)",
        raw_text,
        re.IGNORECASE
    )

    if course_name_match:

        data["course_name"] = (
            course_name_match.group(1)
            .strip()
        )

    # ======================================================
    # QUESTION BLOCKS
    # ======================================================

    lines = [
        line.strip()
        for line in raw_text.splitlines()
        if line.strip()
    ]

    current_question = None
    current_text = []

    for line in lines:

        question_match = re.match(
            r"^(?:Q(?:uestion)?\s*)?(\d+)(?:\s*\(([a-z])\))?",
            line,
            re.IGNORECASE
        )

        if question_match:

            if current_question:

                add_question(
                    data["questions"],
                    current_question,
                    "\n".join(current_text)
                )

            q_no = question_match.group(1)

            sub = question_match.group(2)

            if sub:

                current_question = (
                    f"Q{q_no}({sub.lower()})"
                )

            else:

                current_question = (
                    f"Q{q_no}"
                )

            current_text = [line]

        else:

            if current_question:

                current_text.append(
                    line
                )

    if current_question:

        add_question(
            data["questions"],
            current_question,
            "\n".join(current_text)
        )

    # ======================================================
    # CO ON NEXT LINE SUPPORT
    # ======================================================

    for i, question in enumerate(
        data["questions"]
    ):

        if question["co"] is not None:
            continue

        if i + 1 >= len(
            data["questions"]
        ):
            continue

    return data