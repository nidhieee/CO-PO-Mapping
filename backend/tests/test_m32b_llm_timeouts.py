"""M3.2 follow-up: the LLM clients' timeouts and honest errors (CP and QP).

Connecting has its own 5 s limit; the answer may take OLLAMA_TIMEOUT_SECONDS
(default 900). A read timeout says the model was too slow (no retry); a
connection error says Ollama could not be reached (one retry). The worker
shows the same message on the failed job."""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest
import requests

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from modules.cp import llm_client as cp_client  # noqa: E402
from modules.qp import llm_client as qp_client  # noqa: E402
from services.errors import AIExtractionError, LLMUnavailableError  # noqa: E402
from worker.runner import user_safe_error  # noqa: E402

# The real functions: conftest's autouse fake LLM replaces them during tests
REAL = {"qp": qp_client.generate_json, "cp": cp_client.generate_json}
CLIENTS = {"qp": qp_client, "cp": cp_client}


@pytest.mark.parametrize("kind", ["qp", "cp"])
def test_read_timeout_says_the_model_was_too_slow(kind, monkeypatch):
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "42")
    client = CLIENTS[kind]
    with patch.object(client.requests, "post", side_effect=requests.exceptions.ReadTimeout()) as post, \
            patch.object(client.time, "sleep"):
        with pytest.raises(AIExtractionError) as raised:
            REAL[kind]("prompt")
    assert raised.value.message == "The model took longer than 42 s to answer. Try again, or raise OLLAMA_TIMEOUT_SECONDS."
    assert post.call_count == 1                                   # no retry
    assert post.call_args.kwargs["timeout"] == (5, 42)            # connect 5 s, read from the env
    assert user_safe_error("qp_extract", raised.value) == raised.value.message


@pytest.mark.parametrize("kind", ["qp", "cp"])
def test_connection_error_says_ollama_is_not_reachable(kind):
    client = CLIENTS[kind]
    with patch.object(client.requests, "post", side_effect=requests.exceptions.ConnectionError()) as post, \
            patch.object(client.time, "sleep"):
        with pytest.raises(LLMUnavailableError) as raised:
            REAL[kind]("prompt")
    assert "Could not reach Ollama at 127.0.0.1:11434" in raised.value.message
    assert post.call_count == 2                                   # one retry


@pytest.mark.parametrize("kind", ["qp", "cp"])
def test_default_timeout_and_a_normal_answer(kind, monkeypatch):
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)
    client = CLIENTS[kind]
    response = MagicMock(ok=True)
    response.json.return_value = {"message": {"content": '{"ok": true}'}}
    with patch.object(client.requests, "post", return_value=response) as post:
        assert REAL[kind]("prompt") == {"ok": True}
    assert post.call_args.kwargs["timeout"] == (5, 900)
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "not a number")
    assert client.read_timeout_seconds() == 900
