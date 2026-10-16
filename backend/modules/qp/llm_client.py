import json
import logging
import os
import time

import requests

# Duplicated from modules/cp/llm_client.py by explicit decision - qp and cp
# each keep their own copy rather than sharing one via a common module.

# Sizes and status only, never the prompt or the model's answer: they hold
# document text (S-07, QF-6)
logger = logging.getLogger("attainx.qp.llm")

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))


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

    # One retry on a transient connection/timeout failure before giving up —
    # a single Ollama hiccup shouldn't fail the whole upload.
    response = None
    for attempt in range(2):
        try:
            response = requests.post(
                OLLAMA_URL,
                json=payload,
                timeout=300
            )
            break
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            if attempt == 0:
                time.sleep(2)
                continue
            raise RuntimeError(
                "Could not reach Ollama at 127.0.0.1:11434 — is `ollama serve` running?"
            ) from exc

    if not response.ok:
        logger.debug("Ollama error: status %s, %d chars", response.status_code, len(response.text))

    response.raise_for_status()

    content = response.json()["message"]["content"].strip()

    if content.startswith("```"):
        content = (
            content.replace("```json", "")
                   .replace("```", "")
                   .strip()
        )

    logger.debug("LLM response: %d chars (prompt %d chars)", len(content), len(prompt))

    try:
        return json.loads(content)

    except json.JSONDecodeError:
        logger.debug("LLM response is not valid JSON: %d chars", len(content))

        raise Exception(
            "LLM did not return valid JSON."
        )
