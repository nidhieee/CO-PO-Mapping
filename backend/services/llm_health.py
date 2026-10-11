"""Is the local LLM (Ollama) usable right now? (T0.2a)

The backend never starts or stops Ollama; the developer runs
`ollama serve` when extraction is needed. This module only asks Ollama's
/api/tags — with a short timeout — whether it is up and has the model the
extraction clients use. It backs GET /health/llm and the check the Course
Policy / Question Paper uploads make before they start extracting.
"""

import requests

from modules.cp.llm_client import MODEL_NAME, OLLAMA_URL as _CHAT_URL
from services.errors import LLMUnavailableError

# Same server the extraction clients (modules/*/llm_client.py) talk to
TAGS_URL = _CHAT_URL.rsplit("/api/", 1)[0] + "/api/tags"
CHECK_TIMEOUT_SECONDS = 3


def _fetch_tags() -> dict:
    """Ollama's /api/tags payload. Raises requests.RequestException (or
    ValueError for a non-JSON body) when Ollama is not usable."""
    response = requests.get(TAGS_URL, timeout=CHECK_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def _has_model(tags: dict, model: str) -> bool:
    names = [m.get("name") or "" for m in tags.get("models") or [] if isinstance(m, dict)]
    return any(name == model or name.startswith(model + ":") for name in names)


def check_llm() -> dict:
    """{"status": "ok" | "unavailable", "model": <name>, "model_found": bool}

    "ok" means Ollama answered AND has the model."""
    try:
        tags = _fetch_tags()
    except (requests.RequestException, ValueError):
        return {"status": "unavailable", "model": MODEL_NAME, "model_found": False, "reachable": False}
    found = _has_model(tags if isinstance(tags, dict) else {}, MODEL_NAME)
    return {
        "status": "ok" if found else "unavailable",
        "model": MODEL_NAME,
        "model_found": found,
        "reachable": True,
    }


def require_llm() -> None:
    """Raises LLMUnavailableError (HTTP 503) unless extraction can run.
    Call it right before an extraction, before anything is written."""
    state = check_llm()
    if not state["reachable"]:
        raise LLMUnavailableError(
            "AI service is not running. Start Ollama (ollama serve) and try again."
        )
    if not state["model_found"]:
        raise LLMUnavailableError(
            f"Model {MODEL_NAME} not found in Ollama. "
            f"Check OLLAMA_MODELS or run: ollama pull {MODEL_NAME}."
        )
