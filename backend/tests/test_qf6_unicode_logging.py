"""QF-6: an LLM answer with non-ASCII text ("−", "≤", "→") must not crash
extraction on a Windows console (cp1252), and llm_client.py logs only sizes
and status, never the document text (S-07).

The real `generate_json` functions run here (the autouse fake in conftest
replaces them, so they are captured at import time and put back); only the
HTTP call to Ollama is faked."""

import builtins
import copy
import json
import logging
import os
import sys

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import modules.cp.cp_parser_ai as cp_parser_ai  # noqa: E402
import modules.cp.llm_client as cp_llm  # noqa: E402
import modules.qp.llm_client as qp_llm  # noqa: E402
import modules.qp.qp_parser_ai as qp_parser_ai  # noqa: E402
from tests.conftest import FakeLLMProvider  # noqa: E402

# Captured before the autouse `fake_llm` fixture swaps them out
REAL_CP_GENERATE_JSON = cp_llm.generate_json
REAL_QP_GENERATE_JSON = qp_llm.generate_json

UNICODE = "x − 1 ≤ y → z"


class _FakeResponse:
    def __init__(self, content: str, status: int = 200):
        self._content = content
        self.status_code = status
        self.ok = status < 400
        self.text = json.dumps({"message": {"content": content}}, ensure_ascii=False)

    def json(self):
        return {"message": {"content": self._content}}

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture
def cp1252_console(monkeypatch):
    """A Windows console (cp1252): every print() is encoded strictly, so
    printing "−" raises UnicodeEncodeError as it did in QF-6. Returns the list
    of everything printed. (Patching print itself, not sys.stdout, keeps it
    independent of pytest's own output capture.)"""
    printed: list[str] = []
    real_print = builtins.print

    def console_print(*args, sep=" ", end="\n", file=None, flush=False):
        text = sep.join(str(a) for a in args) + end
        text.encode("cp1252")  # strict, like the console
        printed.append(text)
        real_print(*args, sep=sep, end=end, file=file, flush=flush)

    monkeypatch.setattr(builtins, "print", console_print)
    return printed


def _answer_with(provider_method, payload: dict) -> _FakeResponse:
    schema = payload.get("format")
    prompt = payload["messages"][-1]["content"]
    answer = provider_method(prompt, schema if isinstance(schema, dict) else None)
    return _FakeResponse(json.dumps(answer, ensure_ascii=False))


def test_qp_parse_with_non_ascii_answer_does_not_crash(monkeypatch, cp1252_console, caplog):
    monkeypatch.setattr(qp_parser_ai, "generate_json", REAL_QP_GENERATE_JSON)
    answer = {"questions": [{"question_no": "Q1", "text": f"Show that {UNICODE}.", "marks": 5, "co_ids": ["CO1"]}]}
    monkeypatch.setattr(
        qp_llm.requests, "post", lambda *a, **kw: _FakeResponse(json.dumps(answer, ensure_ascii=False))
    )

    with caplog.at_level(logging.DEBUG, logger="attainx.qp.llm"):
        result = qp_parser_ai.parse_qp_ai({"raw_text": f"Q1. Show that {UNICODE}. [5] CO1"})

    assert result["questions"][0]["text"] == f"Show that {UNICODE}."
    assert any("LLM response:" in r.getMessage() and "chars" in r.getMessage() for r in caplog.records)
    # Sizes only: neither the answer nor the prompt reaches the log
    assert all(UNICODE not in r.getMessage() for r in caplog.records)
    assert cp1252_console == []


def test_cp_parse_with_non_ascii_answer_does_not_crash(monkeypatch, cp1252_console, caplog):
    monkeypatch.setattr(cp_parser_ai, "generate_json", REAL_CP_GENERATE_JSON)
    fixture = copy.deepcopy(FakeLLMProvider().cp_fixture)
    fixture["metadata"]["course_name"] = f"Maths {UNICODE}"
    fixture["course_outcomes"][0]["description"] += f" ({UNICODE})"
    provider = FakeLLMProvider(cp_fixture=fixture)
    monkeypatch.setattr(
        cp_llm.requests, "post", lambda *a, json=None, **kw: _answer_with(provider.cp_generate_json, json)
    )

    with caplog.at_level(logging.DEBUG, logger="attainx.cp.llm"):
        result = cp_parser_ai.parse_cp_ai({"raw_text": f"Course policy {UNICODE}", "tables": []})

    assert result["metadata"]["course_name"] == f"Maths {UNICODE}"
    assert result["course_outcomes"][0]["description"].endswith(f"({UNICODE})")
    assert all(UNICODE not in r.getMessage() for r in caplog.records)
    assert cp1252_console == []


@pytest.mark.parametrize("llm", [cp_llm, qp_llm], ids=["cp", "qp"])
def test_invalid_json_and_ollama_errors_log_sizes_only(llm, monkeypatch, cp1252_console, caplog):
    real = REAL_CP_GENERATE_JSON if llm is cp_llm else REAL_QP_GENERATE_JSON
    logger_name = "attainx.cp.llm" if llm is cp_llm else "attainx.qp.llm"

    monkeypatch.setattr(llm.requests, "post", lambda *a, **kw: _FakeResponse(f"not json {UNICODE}"))
    with caplog.at_level(logging.DEBUG, logger=logger_name), pytest.raises(Exception, match="valid JSON"):
        real(f"prompt {UNICODE}")

    monkeypatch.setattr(llm.requests, "post", lambda *a, **kw: _FakeResponse(f"model failed {UNICODE}", status=500))
    with caplog.at_level(logging.DEBUG, logger=logger_name), pytest.raises(RuntimeError, match="HTTP 500"):
        real(f"prompt {UNICODE}")

    messages = [r.getMessage() for r in caplog.records]
    assert any("not valid JSON" in m for m in messages)
    assert any("Ollama error: status 500" in m for m in messages)
    assert all(UNICODE not in m for m in messages)
    # Nothing was printed to the console at all
    assert cp1252_console == []
