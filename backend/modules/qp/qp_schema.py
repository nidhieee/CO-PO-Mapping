from pydantic import BaseModel
from typing import Optional


class QuestionRecord(BaseModel):
    question_no: str
    marks: Optional[int] = None
    co: Optional[str] = None


class QPResponse(BaseModel):
    questions: list[QuestionRecord]
    warnings: list[str] = []