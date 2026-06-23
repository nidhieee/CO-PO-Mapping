# TODO: Implement Marks extractor logic
import pandas as pd

def extract_marks(file_path, sheet_name):
    return pd.read_excel(file_path, sheet_name=sheet_name)