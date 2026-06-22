import pandas as pd

def calculate_question_attainment(
    marks_df,
    question_info
):

    result = []

    for question, info in question_info.items():

        if question not in marks_df.columns:
            continue

        avg_marks = marks_df[question].mean()

        attainment = (
            avg_marks /
            info["max_marks"]
        ) * 100

        result.append({
            "question": question,
            "co": info["co"],
            "avg_marks": round(avg_marks,2),
            "max_marks": info["max_marks"],
            "attainment": round(attainment,2)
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

        from io import BytesIO
        import pandas as pd

        excel_file = BytesIO(content)

        workbook = pd.ExcelFile(excel_file)

        output = {}

        for sheet in workbook.sheet_names:

            try:

                df = pd.read_excel(
                    excel_file,
                    sheet_name=sheet
                )

                question_columns = []

                for col in df.columns:

                    col = str(col).strip()

                    if col.upper().startswith("Q"):

                        question_columns.append(col)

                question_data = []

                for question in question_columns:

                    avg_marks = df[
                        question
                    ].mean()

                    question_data.append({
                        "question": question,
                        "average_marks": round(
                            float(avg_marks),
                            2
                        )
                    })

                output[sheet] = {
                    "questions":
                    question_data
                }

            except Exception as e:

                output[sheet] = {
                    "error":
                    str(e)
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
  