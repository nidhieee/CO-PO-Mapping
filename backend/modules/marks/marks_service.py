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
def process_marks():
    print("Marks module running...")
  