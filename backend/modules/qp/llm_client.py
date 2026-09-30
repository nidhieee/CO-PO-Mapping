import json
import requests

# Duplicated from modules/cp/llm_client.py by explicit decision - qp and cp
# each keep their own copy rather than sharing one via a common module.

import os

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip('/')
OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/chat"
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")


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
            "num_ctx": 16384
        }
    }

    if schema is None:
        payload["format"] = "json"
    else:
        payload["format"] = schema

    try:
        response = requests.post(
            OLLAMA_URL,
            json=payload,
            timeout=300
        )
    except requests.exceptions.ConnectionError as exc:
        raise RuntimeError(
            "Could not reach Ollama at 127.0.0.1:11434 — is `ollama serve` running?"
        ) from exc

    if not response.ok:
        print("\n========== OLLAMA ERROR RESPONSE ==========\n")
        print(f"Status code: {response.status_code}")
        print(response.text)
        print("\n============================================\n")

    response.raise_for_status()

    content = response.json()["message"]["content"].strip()

    if content.startswith("```"):
        content = (
            content.replace("```json", "")
                   .replace("```", "")
                   .strip()
        )

    print("\n========== LLM RAW RESPONSE ==========\n")
    print(content)
    print("\n======================================\n")

    try:
        return json.loads(content)

    except json.JSONDecodeError:
        print("\n========== INVALID JSON ==========\n")
        print(content)
        print("\n==================================\n")

        raise Exception(
            "LLM did not return valid JSON."
        )
