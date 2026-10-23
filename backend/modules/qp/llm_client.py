import contextvars
import json
import logging
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator, Optional

import requests

# Duplicated from modules/cp/llm_client.py by explicit decision - qp and cp
# each keep their own copy rather than sharing one via a common module.

# Sizes and status only, never the prompt or the model's answer: they hold
# document text (S-07, QF-6)
logger = logging.getLogger("attainx.qp.llm")

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))


# Timeouts: connecting is quick or Ollama is not there; answering can take
# minutes on a long paper (~5 output tokens/s on a laptop). The read timeout
# is OLLAMA_TIMEOUT_SECONDS (default 900).
CONNECT_TIMEOUT_SECONDS = 5


def read_timeout_seconds() -> int:
    try:
        value = int(os.environ.get("OLLAMA_TIMEOUT_SECONDS", "900"))
    except ValueError:
        return 900
    return value if value > 0 else 900


def _unreachable_message() -> str:
    return "Could not reach Ollama at 127.0.0.1:11434 — is `ollama serve` running?"


def _timeout_message(seconds: int) -> str:
    return (
        f"The model took longer than {seconds} s to answer. Try again, or raise OLLAMA_TIMEOUT_SECONDS."
    )


# ── Measuring (M3.1): off unless scripts/bench_qp.py turns it on ─────────────

@dataclass
class LLMMetrics:
    """What scripts/bench_qp.py collects while it runs the pipeline: per LLM
    call the step it ran in, Ollama's token counts and time, and the raw
    answer (kept in memory for --record only; never logged). `step` is set
    by the bench's progress callback. Nothing here changes a request."""

    step: str = ""
    calls: list = field(default_factory=list)


_metrics: contextvars.ContextVar[Optional[LLMMetrics]] = contextvars.ContextVar("qp_llm_metrics", default=None)


@contextmanager
def collect_metrics() -> Iterator[LLMMetrics]:
    """Collects LLMMetrics for the calls made inside the block."""
    metrics = LLMMetrics()
    token = _metrics.set(metrics)
    try:
        yield metrics
    finally:
        _metrics.reset(token)


def _record_call(data: dict, content: str, started: float) -> None:
    metrics = _metrics.get()
    if metrics is None:
        return
    total = data.get("total_duration")
    metrics.calls.append({
        "step": metrics.step,
        "prompt_tokens": data.get("prompt_eval_count"),
        "output_tokens": data.get("eval_count"),
        # Ollama's own total (nanoseconds); the wall clock when it is missing
        "seconds": total / 1e9 if isinstance(total, (int, float)) else time.monotonic() - started,
        "answer": content,
    })


def parse_content(content: str) -> dict:
    """The model's answer as JSON (a ```json fence is tolerated); also used
    by the replay test on recorded answers."""
    content = content.strip()
    if content.startswith("```"):
        content = (
            content.replace("```json", "")
                   .replace("```", "")
                   .strip()
        )
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        logger.debug("LLM response is not valid JSON: %d chars", len(content))
        raise Exception(
            "LLM did not return valid JSON."
        )


def generate_json(prompt: str, schema: dict | None = None) -> dict:
    """
    Sends a prompt to the local Ollama model and returns parsed JSON.

    Args:
        prompt: Prompt to send to the model.
        schema: A real JSON Schema (type/properties/required/additionalProperties),
            NOT an example-shaped dict. Ollama's `format` field enforces actual
            JSON Schema via constrained decoding - an example-shaped dict with
            fixed literal keys can cause the model to echo the example back
            unchanged instead of extracting real data.

    Returns:
        Parsed JSON as a Python dictionary.
    """

    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are an expert academic document parser.\n"
                    "Your ONLY job is to extract structured information.\n"
                    "Return ONLY valid JSON.\n"
                    "Never explain.\n"
                    "Never summarize.\n"
                    "Never answer in English.\n"
                    "Never use markdown.\n"
                    "Never wrap JSON inside ```.\n"
                    "Do not include any text before or after the JSON."
                )
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "stream": False,
        "options": {
            "temperature": 0,
            # Question papers can run long (multi-page exams). Matches the
            # value settled on for cp after testing showed 8192 truncated
            # content near the end of longer documents.
            "num_ctx": OLLAMA_NUM_CTX
        }
    }

    if schema is None:
        payload["format"] = "json"
    else:
        payload["format"] = schema

    # One retry on a connection failure (a single Ollama hiccup shouldn't
    # fail the whole upload). A read timeout is not retried: it would only
    # double the wait. Both say what happened (the job shows the message).
    from services.errors import AIExtractionError, LLMUnavailableError

    response = None
    read_timeout = read_timeout_seconds()
    started = time.monotonic()
    for attempt in range(2):
        try:
            response = requests.post(
                OLLAMA_URL,
                json=payload,
                timeout=(CONNECT_TIMEOUT_SECONDS, read_timeout)
            )
            break
        except requests.exceptions.ReadTimeout as exc:
            raise AIExtractionError(_timeout_message(read_timeout)) from exc
        except (requests.exceptions.ConnectionError, requests.exceptions.ConnectTimeout) as exc:
            if attempt == 0:
                time.sleep(2)
                continue
            raise LLMUnavailableError(_unreachable_message()) from exc

    if not response.ok:
        logger.debug("Ollama error: status %s, %d chars", response.status_code, len(response.text))

    response.raise_for_status()

    data = response.json()
    content = data["message"]["content"].strip()
    _record_call(data, content, started)

    logger.debug("LLM response: %d chars (prompt %d chars)", len(content), len(prompt))

    return parse_content(content)
