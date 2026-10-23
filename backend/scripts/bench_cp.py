"""Course policy extraction bench (M3.4): time and accuracy on one CP.

    cd backend
    python -m scripts.bench_cp <pdf> --expected <expected.json> [--record] [--out report.md]

Runs the real pipeline — `modules/cp/cp_service.process_cp` (Ollama; the
evaluation-scheme table and the CO × assessment table are read by code) —
and reports:

  * timing: each pipeline step and each LLM call (prompt tokens, output
    tokens, seconds, from Ollama's answer), and the total;
  * accuracy against the expected file (modules/cp/cp_scoring.py): course,
    COs, POs, PSOs, mapping cells, scheme rows (type and group included),
    CO × assessment table, and an overall score.

--record also saves the PDF's text, its tables and every raw LLM answer
(with the step it answered) to backend/tests/fixtures/cp/<name>.recorded.json
for the replay test (tests/test_m34_cp_baseline.py), and fills the expected
file's `baseline_score` when it is still null. Nothing touches the database.
Exit code 0 always (a report); the last line is "time Xs · score Y%".
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from unittest.mock import patch

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

FIXTURES = backend_dir / "tests" / "fixtures" / "cp"


def run_pipeline(content: bytes, filename: str, *, answers: Optional[list[dict]] = None,
                 extracted: Optional[dict] = None) -> dict:
    """process_cp, timed. With `answers` ([{step, answer}]) and `extracted`
    (the PDF's text and tables) the recorded LLM answers are replayed — each
    step takes the next answer recorded for it — instead of calling Ollama.
    Returns {output, steps: [(name, seconds)], calls, extracted, seconds}."""
    from modules.cp import llm_client
    from modules.cp.cp_extractor import extract_cp
    from modules.cp.cp_service import process_cp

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
            by_step: dict[str, list[str]] = {}
            for item in answers:
                by_step.setdefault(item.get("step") or "", []).append(item.get("answer") or "")

            def replay(prompt: str, schema=None) -> dict:
                queue = by_step.get(metrics.step) or []
                if not queue:
                    raise RuntimeError(f"The recording has no LLM answer for the step \"{metrics.step}\".")
                answer = queue.pop(0)
                metrics.calls.append({"step": metrics.step, "prompt_tokens": None, "output_tokens": None,
                                      "seconds": 0.0, "answer": answer})
                return llm_client.parse_content(answer)

            stack.enter_context(patch("modules.cp.cp_parser_ai.generate_json", replay))
            stack.enter_context(patch("modules.cp.cp_service.extract_cp", return_value=extracted or {}))
            pdf = extracted or {}
        else:
            pdf = extract_cp(content, filename)

        result = process_cp(content, filename, progress=progress)
        progress("Done")
        steps.pop()
        calls = list(metrics.calls)
    return {
        "output": result["parsed_data"], "steps": [(n, s) for n, s in steps], "calls": calls,
        "extracted": {"raw_text": pdf.get("raw_text", ""), "pages": pdf.get("pages", []), "tables": pdf.get("tables", [])},
        "seconds": time.monotonic() - started,
    }


def replay_recording(recorded: dict) -> dict:
    """The pipeline on a recording (no Ollama, no PDF)."""
    return run_pipeline(b"", recorded.get("filename") or "recorded.pdf",
                        answers=recorded.get("answers") or [], extracted=recorded.get("extracted") or {})


def report(name: str, model: str, run: dict, scored) -> list[str]:
    from modules.cp import cp_scoring

    source = (run["output"].get("assessment_scheme_source") or {})
    lines = [f"# CP bench — {name}", "", f"Model: {model}", "", "## Time", "",
             "| Step | Seconds |", "|---|---|"]
    for step, seconds in run["steps"]:
        lines.append(f"| {step} | {seconds:.1f} |")
    lines += ["", "| LLM call | Step | Prompt tokens | Output tokens | Seconds |", "|---|---|---|---|---|"]
    for i, call in enumerate(run["calls"], start=1):
        lines.append(f"| {i} | {call['step']} | {call['prompt_tokens'] if call['prompt_tokens'] is not None else '–'} | "
                     f"{call['output_tokens'] if call['output_tokens'] is not None else '–'} | {call['seconds']:.1f} |")
    lines += ["", f"**Total: {run['seconds']:.1f} s**", "",
              f"Assessment scheme: {'the table on page ' + str(source.get('page')) if source.get('source') == 'table' else 'the LLM (no table found)'}.",
              "", "## Accuracy", "", *cp_scoring.markdown(scored), ""]
    return lines


def summary(run: dict, scored) -> str:
    return f"time {run['seconds']:.0f}s · score {scored.percent:.1f}%"


def main(argv: Optional[list[str]] = None, *, out: Callable[[str], None] = print) -> int:
    parser = argparse.ArgumentParser(description="Time and score the CP extraction on one course policy.")
    parser.add_argument("pdf")
    parser.add_argument("--expected", required=True)
    parser.add_argument("--record", action="store_true", help="save the PDF text, tables and raw LLM answers for the replay test")
    parser.add_argument("--out", help="also write the report to this markdown file")
    args = parser.parse_args(argv)

    from config import load_root_env

    load_root_env()
    from modules.cp import cp_scoring
    from modules.cp.llm_client import MODEL_NAME
    from services import llm_health

    expected_path = Path(args.expected)
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    name = expected.get("name") or Path(args.pdf).stem
    try:
        llm_health.require_llm()
    except Exception as exc:
        out(f"Ollama is not ready ({getattr(exc, 'message', exc)}); start `ollama serve` and try again.")
        return 0
    out(f"Ollama is up; model {MODEL_NAME}. Extracting {Path(args.pdf).name} (5–10 minutes) …")

    content = Path(args.pdf).read_bytes()
    run = run_pipeline(content, Path(args.pdf).name)
    scored = cp_scoring.score(run["output"], expected)
    lines = report(name, MODEL_NAME, run, scored)

    if args.record:
        FIXTURES.mkdir(parents=True, exist_ok=True)
        recorded_path = FIXTURES / f"{name}.recorded.json"
        recorded_path.write_text(json.dumps({
            "name": name, "model": MODEL_NAME, "filename": Path(args.pdf).name,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "extracted": run["extracted"],
            "answers": [{"step": c["step"], "answer": c["answer"]} for c in run["calls"]],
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
