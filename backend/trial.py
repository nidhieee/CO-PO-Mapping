import pandas as pd

# ----------------------------
# QUESTION DATA
# ----------------------------

question_avg = {
    "Q2": 2.06,
    "Q3": 1.97,
    "Q4": 2.43
}

max_marks = {
    "Q2": 3,
    "Q3": 3,
    "Q4": 3
}

co_map = {
    "Q2": "CO1",
    "Q3": "CO1",
    "Q4": "CO2"
}

# ----------------------------
# QUESTION ATTAINMENT
# ----------------------------

question_report = []

for q in question_avg:

    attainment = round(
        (question_avg[q] / max_marks[q]) * 100,
        2
    )

    question_report.append([
        q,
        co_map[q],
        question_avg[q],
        max_marks[q],
        attainment
    ])

question_df = pd.DataFrame(
    question_report,
    columns=[
        "Question",
        "CO",
        "Average Marks",
        "Maximum Marks",
        "Attainment %"
    ]
)

# ----------------------------
# CO ATTAINMENT
# ----------------------------

co_scores = {}

for row in question_report:

    co = row[1]
    attainment = row[4]

    if co not in co_scores:
        co_scores[co] = []

    co_scores[co].append(attainment)

co_report = []

for co, values in co_scores.items():

    avg = round(
        sum(values) / len(values),
        2
    )

    co_report.append([co, avg])

co_df = pd.DataFrame(
    co_report,
    columns=[
        "CO",
        "CO Attainment %"
    ]
)

# ----------------------------
# EXPORT EXCEL
# ----------------------------

with pd.ExcelWriter(
    "Final_CO_Report.xlsx"
) as writer:

    question_df.to_excel(
        writer,
        sheet_name="Question_Attainment",
        index=False
    )

    co_df.to_excel(
        writer,
        sheet_name="CO_Attainment",
        index=False
    )

print("\nREPORT GENERATED SUCCESSFULLY")
print("File Name: Final_CO_Report.xlsx")