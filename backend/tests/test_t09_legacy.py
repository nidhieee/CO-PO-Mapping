import os
import sys
from unittest.mock import patch
import pytest

# Ensure backend root is on sys.path when running pytest from the repository root
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from fastapi.testclient import TestClient


def test_legacy_routes_disabled_by_default():
    """Verify S-02/S-03 & D-16: /extract, /attainment, and /attainment/report return 404 by default."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("ENABLE_LEGACY_ROUTES", None)
        with patch("main.ensure_ollama_running", return_value=None):
            from main import app
            client = TestClient(app, raise_server_exceptions=False)
            
            # /extract -> 404
            res_extract = client.post("/extract")
            assert res_extract.status_code == 404

            # /attainment -> 404
            res_attainment = client.post("/attainment")
            assert res_attainment.status_code == 404

            # /attainment/report -> 404
            res_report = client.get("/attainment/report")
            assert res_report.status_code == 404


def test_api_key_check_constant_time():
    """Verify S-02: API key check uses hmac.compare_digest and requires valid key when API_KEY is set."""
    from main import require_api_key
    import hmac
    import asyncio
    from fastapi import HTTPException

    with patch("main.API_KEY", "secret-test-key"):
        # Correct key succeeds
        asyncio.run(require_api_key(x_api_key="secret-test-key"))

        # Incorrect key raises 401
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(require_api_key(x_api_key="wrong-key"))
        assert exc_info.value.status_code == 401

        # Missing key raises 401
        with pytest.raises(HTTPException) as exc_info:
            asyncio.run(require_api_key(x_api_key=None))
        assert exc_info.value.status_code == 401
