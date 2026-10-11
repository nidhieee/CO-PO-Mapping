import logging
import os
from unittest.mock import patch
from fastapi.testclient import TestClient

logger = logging.getLogger(__name__)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    # Mock the ensure_ollama_running function so startup doesn't fail
    with patch("main.ensure_ollama_running", return_value=None):
        from main import app
        client = TestClient(app)

        logger.info("=== GET /health/db ===")
        health_response = client.get("/health/db")
        logger.info("Status: %s", health_response.status_code)
        logger.info("Response: %s", health_response.json())

        logger.info("=== GET /api/v1/courses ===")
        courses_response = client.get("/api/v1/courses")
        logger.info("Status: %s", courses_response.status_code)
        try:
            logger.info("Response: %s", courses_response.json())
        except Exception:
            logger.info("Response (raw): %s", courses_response.text)

        logger.info("=== GET /api/v1/classes ===")
        classes_response = client.get("/api/v1/classes")
        logger.info("Status: %s", classes_response.status_code)
        try:
            logger.info("Response: %s", classes_response.json())
        except Exception:
            logger.info("Response (raw): %s", classes_response.text)

