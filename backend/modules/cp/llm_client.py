import json
import os
import time

import requests

<<<<<<< HEAD
import os

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip('/')
OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/chat"
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")
=======
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen2.5:7b"
OLLAMA_NUM_CTX = int(os.environ.get("OLLAMA_NUM_CTX", "16384"))
>>>>>>> 29967e6e4e5292c56e7a9b8a526b455e81f04c5d


def generate_json(prompt: str, schema: dict | None = None) -> dict:
    """
    Sends a prompt to the local Ollama model and returns parsed JSON.

    Args:
        prompt: Prompt to send to the model.
        schema: Optional JSON schema. If provided, Ollama will enforce it.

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
            # Bumped from 8192. Longer Course Policy documents (~27-28K chars,
            # ~7,000 tokens of raw_text alone) plus the mapping prompt's own
            # instructions and table data were leaving very little headroom at
            # 8192, which risks truncating content that sits near the end of
            # the document (e.g. a PO list placed right before the mapping
            # table). Safe to raise now that OLLAMA_KV_CACHE_TYPE=q8_0 roughly
            # halves KV cache memory vs the default f16, freeing VRAM headroom
            # on the 4GB card this runs on.
            "num_ctx": OLLAMA_NUM_CTX
        }
    }

    # Enforce JSON output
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
        print("\n========== OLLAMA ERROR RESPONSE ==========\n")
        print(f"Status code: {response.status_code}")
        print(response.text)
        print("\n============================================\n")

    response.raise_for_status()

    content = response.json()["message"]["content"].strip()

    # Remove markdown fences if the model still adds them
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