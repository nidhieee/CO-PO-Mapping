"""Question paper extraction bench (M3.1): time and accuracy on one paper.

    cd backend
    python -m scripts.bench_qp <pdf> --expected <expected.json> [--record] [--out report.md]

Runs the real pipeline — `modules/qp/qp_service.process_qp` (Ollama), then the
same save-time structuring uploads use (`question_service._save_extracted_questions`:
parents from the numbering, CO tags matched to the course's COs) on an
in-memory stand-in, so the database is never touched — and reports:

  * timing: each pipeline step and each LLM call (prompt tokens, output
    tokens, seconds, from Ollama's answer), and the total;
  * accuracy against the expected file (modules/qp/qp_scoring.py): leaves
    found (missing / extra), parents, parent links, numbering, marks, CO tags,
    compulsory, Bloom's level, optional groups and k, and an overall score.

--record also saves the PDF's text and every raw LLM answer to
backend/tests/fixtures/qp/<paper>.recorded.json for the replay test
(tests/test_m31_qp_baseline.py), and fills the expected file's
`baseline_score` when it is still null. Exit code 0 always (a report);
the last line is "time Xs · score Y% · leaves a/b".
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Optional
from unittest.mock import patch

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

FIXTURES = backend_dir / "tests" / "fixtures" / "qp"


# ══════════════════════════════════════════════════════════════════════════════
# Save-time structuring without a database
# ══════════════════════════════════════════════════════════════════════════════

class _MemorySession:
    """Enough of a Session for question_service._save_extracted_questions:
    add() keeps the rows, flush() gives them ids. Nothing reaches a database."""

    def __init__(self):
        self.rows: list = []

    def add(self, row) -> None:
        self.rows.append(row)

    def flush(self) -> None:
        for row in self.rows:
            if getattr(row, "id", None) is None:
                row.id = uuid.uuid4()


def _top(question, by_id: dict):
    seen = set()
    while question.parent_question_id in by_id and question.id not in seen:
        seen.add(question.id)
        question = by_id[question.parent_question_id]
    return question


def structure(questions: list[dict], co_codes: list[str], kind: str = "Mid-Term",
              choice_rule: Optional[dict] = None) -> dict:
    """The extracted questions as uploads would save them, as plain dicts
    for qp_scoring: {questions, groups}. With the paper's choice rule the
    group is created as on upload (M3.3); otherwise the review's suggestion."""
    from models import Question, QuestionCOMapping, QuestionGroup
    from services.question_service import _save_extracted_questions

    cos = [SimpleNamespace(id=uuid.uuid4(), code=code) for code in co_codes]
    code_by_id = {co.id: co.code for co in cos}
    session = _MemorySession()
    assessment = SimpleNamespace(id=uuid.uuid4(), class_id=uuid.uuid4(), type=kind)
    rows, _, _ = _save_extracted_questions(
        session, assessment, SimpleNamespace(course_outcomes=cos), questions, choice_rule=choice_rule,
    )
    tags: dict = {}
    for row in session.rows:
        if isinstance(row, QuestionCOMapping):
            tags.setdefault(row.question_id, []).append(code_by_id[row.co_id])
    by_id = {q.id: q for q in rows if isinstance(q, Question)}
    out = []
    for q in rows:
        raw = q.raw_data if isinstance(q.raw_data, dict) else {}
        parent = by_id.get(q.parent_question_id)
        out.append({
            "question_no": q.question_no,
            "parent": parent.question_no if parent is not None else None,
            "marks": None if raw.get("derived_parent") else (float(q.max_marks) if q.max_marks is not None else None),
            "co_codes": sorted(tags.get(q.id, [])),
            "bloom_levels": list(q.bloom_levels or []),
            "bloom_level": max(q.bloom_levels) if q.bloom_levels else raw.get("bloom_level"),
            "compulsory": q.is_compulsory,
            "choice_group": q.choice_group,
            "choose_count": raw.get("choose_count"),
        })
    created = [g for g in session.rows if isinstance(g, QuestionGroup)]
    if created:
        return {"questions": out, "groups": [
            {"members": [q.question_no for q in rows if q.group_id == g.id], "choose": g.choose_count}
            for g in created
        ]}
    # Optional groups the review would suggest: top-level questions sharing a choice label
    groups: dict = {}
    for q in rows:
        if q.parent_question_id is not None or q.is_compulsory is True:
            continue
        label = (q.choice_group or "").strip().lower()
        if not label:
            labels = {(r.choice_group or "").strip().lower() for r in rows if r is not q and _top(r, by_id) is q}
            label = labels.pop() if len(labels) == 1 else ""
        if label:
            groups.setdefault(label, []).append(q)
    found = []
    for members in groups.values():
        if len(members) < 2:
            continue
        counts = {m.get("choose_count") for m in (q.raw_data if isinstance(q.raw_data, dict) else {} for q in members)}
        counts.discard(None)
        found.append({"members": [q.question_no for q in members], "choose": counts.pop() if len(counts) == 1 else None})
    return {"questions": out, "groups": found}


# ══════════════════════════════════════════════════════════════════════════════
# Running the pipeline (live, or replaying recorded answers)
# ══════════════════════════════════════════════════════════════════════════════

def run_pipeline(content: bytes, filename: str, co_codes: list[str], *, answers: Optional[list[str]] = None,
                 pdf_text: Optional[str] = None) -> dict:
    """process_qp + structure(). With `answers` (and `pdf_text`) the
    recorded LLM answers are replayed in order instead of calling Ollama.
    Returns {output, raw, steps: [(name, seconds)], calls, pdf_text, seconds}."""
    from modules.qp import llm_client
    from modules.qp.qp_service import process_qp
    from shared.pdf_utils import extract_pdf_text

    steps: list[list] = []
    started = time.monotonic()

    with ExitStack() as stack:
        metrics = stack.enter_context(llm_client.collect_metrics())

        def progress(step: str) -> None:
            now = time.monotonic()
            if steps:
                steps[-1][1] = now - steps[-1][1]
            steps.append([step, now])
            metrics.step = step

        if answers is not None:
            queue = list(answers)

            def replay(prompt: str, schema=None) -> dict:
                if not queue:
                    raise RuntimeError("The recording has fewer LLM answers than the pipeline asked for.")
                answer = queue.pop(0)
                metrics.calls.append({"step": metrics.step, "prompt_tokens": None, "output_tokens": None,
                                      "seconds": 0.0, "answer": answer})
                return llm_client.parse_content(answer)

            stack.enter_context(patch("modules.qp.qp_parser_ai.generate_json", replay))
            stack.enter_context(patch(
                "modules.qp.qp_service.extract_pdf_text",
                return_value={"raw_text": pdf_text or "", "pages": [pdf_text or ""], "tables": []},
            ))
            text = pdf_text or ""
        else:
            text = extract_pdf_text(content).get("raw_text", "")

        validated = [{"id": code, "description": ""} for code in co_codes]
        result = process_qp(content, filename, validated_cos=validated, progress=progress)
        progress("Structuring")
        output = structure(result["parsed_data"].get("questions") or [], co_codes,
                           choice_rule=result["parsed_data"].get("choice_rule"))
        output["raw_questions"] = result["parsed_data"].get("questions") or []
        progress("Done")
        steps.pop()
        calls = list(metrics.calls)
    return {
        "output": output, "raw": result["parsed_data"], "steps": [(n, s) for n, s in steps],
        "calls": calls, "pdf_text": text, "seconds": time.monotonic() - started,
    }


def replay_recording(recorded: dict) -> dict:
    """The pipeline on a recording (no Ollama, no PDF)."""
    return run_pipeline(
        b"", recorded.get("filename") or "recorded.pdf", recorded.get("course_outcomes") or [],
        answers=recorded.get("answers") or [], pdf_text=recorded.get("pdf_text") or "",
    )


# ══════════════════════════════════════════════════════════════════════════════
# The report
# ══════════════════════════════════════════════════════════════════════════════

def report(paper: str, model: str, run: dict, scored) -> list[str]:
    from modules.qp import qp_scoring

    lines = [f"# QP bench — {paper}", "", f"Model: {model}", "", "## Time", "",
             "| Step | Seconds |", "|---|---|"]
    for name, seconds in run["steps"]:
        lines.append(f"| {name} | {seconds:.1f} |")
    lines += ["", "| LLM call | Step | Prompt tokens | Output tokens | Seconds |", "|---|---|---|---|---|"]
    for i, call in enumerate(run["calls"], start=1):
        lines.append(f"| {i} | {call['step']} | {call['prompt_tokens'] if call['prompt_tokens'] is not None else '–'} | "
                     f"{call['output_tokens'] if call['output_tokens'] is not None else '–'} | {call['seconds']:.1f} |")
    lines += ["", f"**Total: {run['seconds']:.1f} s**", "", "## Accuracy", "", *qp_scoring.markdown(scored), ""]
    return lines


def summary(run: dict, scored) -> str:
    leaves = scored.categories["leaves"]
    return f"time {run['seconds']:.0f}s · score {scored.percent:.1f}% · leaves {leaves.right}/{leaves.total}"


def main(argv: Optional[list[str]] = None, *, out: Callable[[str], None] = print) -> int:
    parser = argparse.ArgumentParser(description="Time and score the QP extraction on one paper.")
    parser.add_argument("pdf")
    parser.add_argument("--expected", required=True)
    parser.add_argument("--record", action="store_true", help="save the PDF text and raw LLM answers for the replay test")
    parser.add_argument("--out", help="also write the report to this markdown file")
    args = parser.parse_args(argv)

    from config import load_root_env

    load_root_env()
    from modules.qp import qp_scoring
    from modules.qp.llm_client import MODEL_NAME
    from services import llm_health

    expected_path = Path(args.expected)
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    paper = expected.get("paper") or Path(args.pdf).stem
    try:
        llm_health.require_llm()
    except Exception as exc:
        out(f"Ollama is not ready ({getattr(exc, 'message', exc)}); start `ollama serve` and try again.")
        return 0
    out(f"Ollama is up; model {MODEL_NAME}. Extracting {Path(args.pdf).name} (a few minutes) …")

    content = Path(args.pdf).read_bytes()
    run = run_pipeline(content, Path(args.pdf).name, expected.get("course_outcomes") or [])
    scored = qp_scoring.score(run["output"], expected)
    lines = report(paper, MODEL_NAME, run, scored)

    if args.record:
        FIXTURES.mkdir(parents=True, exist_ok=True)
        recorded_path = FIXTURES / f"{paper}.recorded.json"
        recorded_path.write_text(json.dumps({
            "paper": paper, "model": MODEL_NAME, "filename": Path(args.pdf).name,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "course_outcomes": expected.get("course_outcomes") or [],
            "pdf_text": run["pdf_text"], "answers": [c["answer"] for c in run["calls"]],
        }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        lines.append(f"Recorded to {recorded_path.relative_to(backend_dir)}.")
        if expected.get("baseline_score") is None:
            expected["baseline_score"] = round(scored.percent, 1)
            expected_path.write_text(json.dumps(expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            lines.append(f"baseline_score set to {expected['baseline_score']} in {expected_path.name}.")

    text = "\n".join(lines) + "\n"
    out(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    out(summary(run, scored))
    return 0


if __name__ == "__main__":
    sys.exit(main())
