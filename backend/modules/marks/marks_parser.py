def parse_marks(df):

    parsed = []

    for _, row in df.iterrows():

        roll_no = row["Roll No"]

        for column in df.columns:

            if str(column).startswith("Q"):

                parsed.append({
                    "roll_no": roll_no,
                    "question": column,
                    "marks": row[column]
                })

    return parsed