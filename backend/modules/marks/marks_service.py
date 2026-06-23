import pandas as pd
from io import BytesIO


def calculate_question_attainment(
    marks_df,
    question_info
):

    result = []

    for question, info in question_info.items():

        if question not in marks_df.columns:
            continue

        avg_marks = pd.to_numeric(
            marks_df[question],
            errors="coerce"
        ).mean()

        attainment = (
            avg_marks /
            info["max_marks"]
        ) * 100

        result.append({
            "question": question,
            "co": info["co"],
            "avg_marks": round(avg_marks, 2),
            "max_marks": info["max_marks"],
            "attainment": round(attainment, 2)
        })

    return pd.DataFrame(result)


def calculate_co_attainment(
    question_attainment_df
):

    return (
        question_attainment_df
        .groupby("co")["attainment"]
        .mean()
        .reset_index()
        .rename(
            columns={
                "attainment":
                "co_attainment"
            }
        )
    )


def process_marks(content, filename):

    try:

        workbook = pd.ExcelFile(
            BytesIO(content)
        )

        output = {}

        for sheet in workbook.sheet_names:

            print("\n====================")
            print("FOUND SHEET:", sheet)

            try:

                df = pd.read_excel(
                    BytesIO(content),
                    sheet_name=sheet,
                    header=1
                )

                print(df.head(10).to_string())

                question_columns = []

                for col in df.columns:

                    col_str = str(col).strip()

                    if "Q" in col_str.upper():

                        question_columns.append(
                            col_str
                        )

                print(
                    "QUESTION COLUMNS:",
                    question_columns
                )

                question_data = []

                for question in question_columns:

                    avg_marks = pd.to_numeric(
                        df[question],
                        errors="coerce"
                    ).mean()

                    question_data.append({
                        "question": question,
                        "average_marks": round(
                            float(avg_marks),
                            2
                        )
                        if pd.notna(avg_marks)
                        else 0
                    })

                output[sheet] = {
                    "questions":
                    question_data
                }

            except Exception as sheet_error:

                output[sheet] = {
                    "error":
                    str(sheet_error)
                }

        return {
            "status": "success",
            "filename": filename,
            "sheets": output
        }

    except Exception as e:

        return {
            "status": "error",
            "message": str(e)
        }