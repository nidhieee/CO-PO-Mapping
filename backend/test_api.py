import os
from unittest.mock import patch
from fastapi.testclient import TestClient

# Mock the ensure_ollama_running function so startup doesn't fail
with patch("main.ensure_ollama_running", return_value=None):
    from main import app
    client = TestClient(app)
    
    print("=== GET /health/db ===")
    health_response = client.get("/health/db")
    print(f"Status: {health_response.status_code}")
    print(f"Response: {health_response.json()}")

    print("\n=== GET /api/v1/courses ===")
    courses_response = client.get("/api/v1/courses")
    print(f"Status: {courses_response.status_code}")
    try:
        print(f"Response: {courses_response.json()}")
    except:
        print(f"Response (raw): {courses_response.text}")
    
    print("\n=== GET /api/v1/classes ===")
    classes_response = client.get("/api/v1/classes")
    print(f"Status: {classes_response.status_code}")
    try:
        print(f"Response: {classes_response.json()}")
    except:
        print(f"Response (raw): {classes_response.text}")
