import pandas as pd
import io

def extract_excel(content: bytes) -> dict:
    try:
        df = pd.read_excel(io.BytesIO(content))
        df = df.fillna("")
        columns = [str(col) for col in df.columns.tolist()]
        rows = df.to_dict(orient="records")
        return {
            "columns": columns,
            "rows": rows
        }
    except Exception as e:
        return {
            "columns": [],
            "rows": []
        }
