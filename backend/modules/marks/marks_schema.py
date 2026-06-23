from dataclasses import dataclass

@dataclass
class QuestionAttainment:

    question: str
    co: str
    avg_marks: float
    max_marks: float
    attainment: float


@dataclass
class COAttainment:

    co: str
    attainment: float