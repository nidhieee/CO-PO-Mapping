# AI Integration

This module details how the system interfaces with large language models to extract structured data from unstructured academic documents (Course Policies and Question Papers).

## Design & Architecture

The backend utilizes `qwen2.5:7b` running locally via Ollama to perform NLP extraction. The system defines specialized Pydantic schema validation structures, converts them into strict JSON prompts, and sends them to the Ollama API endpoint (typically `http://localhost:11434/api/generate`). 

The interaction is handled by isolated client files (`backend/modules/cp/llm_client.py` and `backend/modules/qp/llm_client.py`).

## Corrections & Bug Fixes

- **Startup Crash Behavior**: Historically, `main.py` explicitly checked if Ollama was running on port 11434 at startup. If it wasn't, the server crashed immediately with a `RuntimeError` rather than failing gracefully or degrading functionality. The error message was minimal and provided no actionable advice to the developer (e.g., ensuring `qwen2.5:7b` is pulled).
- **Duplicate Client Code**: The `llm_client.py` is perfectly duplicated between the `cp` and `qp` modules, reading the exact same environment variables and implementing identical `generate_json()` logic. This violates DRY and is slated for consolidation.

## Open Questions / Deferred

- **Model Flexibility**: Why `qwen2.5:7b` specifically? While it performs well on local hardware for extraction tasks, should the system support alternative local models (e.g., `llama3.1`) or cloud providers (OpenAI/Anthropic) via configuration?
- **Missing Retry Logic**: The `requests.post` call to Ollama lacks exponential backoff or retry logic. If the local GPU is saturated, the request fails permanently, disrupting the user experience.

## Implementation Timeline

| Date | Changes |
|---|---|
| 2026-08-28 | Introduced Ollama integration for CP and QP extraction. |
| 2026-09-05 | Identified duplicate client logic and lack of transient failure retries. |
