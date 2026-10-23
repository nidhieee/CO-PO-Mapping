from pydantic import BaseModel
from typing import List, Optional


class QuestionRecord(BaseModel):
    question_no: str
    text: str = ""
    # float, not int: real question papers include half-mark items
    # (e.g. "CO-1,BL-3[0.5]" appears in this exact codebase's own parser
    # docstring) - int would reject valid marks.
    # Optional/None (not a 0.0 default): a real 0-mark question and a
    # question whose marks genuinely couldn't be determined from the text
    # are different things, and the validator needs to tell them apart.
    marks: Optional[float] = None
    section: Optional[str] = None
    is_compulsory: Optional[bool] = None
    choice_group: Optional[str] = None
    # Empty list means this question had no CO tag in the source PDF -
    # not "CO unknown", just "not tagged". A frontend tick-table only
    # needs to show rows where co_ids is empty; questions that already
    # came tagged don't need faculty re-confirmation. This replaces a
    # single whole-document co_tags_present flag, since it also handles
    # partially-tagged papers without extra logic.
    co_ids: List[str] = []
    # Bloom's levels printed beside the question ("BL-1,3" -> [1, 3]); set by
    # the deterministic post-pass (qp_text_rules), not asked of the LLM (M3.3)
    bloom_levels: List[int] = []
    # k of the optional group this question is in ("attempt any 2" -> 2), from
    # the paper's instructions (qp_text_rules); None when not stated
    choose_count: Optional[int] = None


class QPResponse(BaseModel):
    questions: List[QuestionRecord] = []
    warnings: List[str] = []
