"""Supabase Auth Admin API — the few calls the admin panel needs (T1.6).

Uses SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY. The service-role key
bypasses every access rule of the Supabase project, so it lives ONLY in
the backend's environment: it is never sent to the browser, never
returned by an endpoint and never logged. Passwords pass through here to
Supabase and are not logged or stored either.

Only services/admin_service.py calls this module, after it has checked
that the acting user is an ADMIN. Tests replace these functions.
"""

import logging
from typing import Optional
from uuid import UUID

import requests

from config import get_env, get_supabase_url
from services.errors import AuthProviderError, ConflictError

logger = logging.getLogger("attainx.auth")

TIMEOUT_SECONDS = 15
# Supabase has no "forever": about 100 years
BAN_FOREVER = "876000h"
BAN_NONE = "none"

NOT_CONFIGURED_MESSAGE = (
    "User management is not set up on the server: SUPABASE_SERVICE_ROLE_KEY is missing."
)
UNREACHABLE_MESSAGE = "The sign-in service could not be reached. Please try again."
FAILED_MESSAGE = "The sign-in service refused the request. Please try again."
EMAIL_TAKEN_MESSAGE = "An account with this email already exists."
NO_ACCOUNT_MESSAGE = "This user has no sign-in account."


def _call(method: str, path: str, body: Optional[dict] = None) -> requests.Response:
    """One Admin API request. Raises AuthProviderError when it cannot be
    made; the caller reads the status of what comes back."""
    base, key = get_supabase_url(), get_env("SUPABASE_SERVICE_ROLE_KEY")
    if not base or not key:
        raise AuthProviderError(NOT_CONFIGURED_MESSAGE)
    try:
        response = requests.request(
            method, f"{base}/auth/v1/admin{path}", json=body, timeout=TIMEOUT_SECONDS,
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
        )
    except requests.RequestException as exc:
        # Only the kind of failure: the exception text can hold the URL, never the key
        logger.error("Supabase Admin API %s %s failed: %s", method, path, type(exc).__name__)
        raise AuthProviderError(UNREACHABLE_MESSAGE) from exc
    if response.status_code >= 400:
        # Status only: a request body (with a password) is never logged
        logger.warning("Supabase Admin API %s %s -> %s", method, path, response.status_code)
    return response


def _error_code(response: requests.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return ""
    return " ".join(
        str(body.get(key) or "") for key in ("error_code", "code", "msg", "message", "error")
    ).lower() if isinstance(body, dict) else ""


def _require_ok(response: requests.Response, *, missing_ok: bool = False) -> None:
    if response.status_code < 400 or (missing_ok and response.status_code == 404):
        return
    if response.status_code == 404:
        raise AuthProviderError(NO_ACCOUNT_MESSAGE)
    raise AuthProviderError(FAILED_MESSAGE)


def create_user(email: str, password: str, full_name: str) -> UUID:
    """Creates a confirmed auth user who can sign in with `password` at
    once. Returns the new user's id. ConflictError if the email is taken."""
    response = _call("POST", "/users", {
        "email": email, "password": password, "email_confirm": True,
        "user_metadata": {"full_name": full_name},
    })
    if response.status_code in (400, 409, 422) and (
        "exists" in _error_code(response) or "already" in _error_code(response)
    ):
        raise ConflictError(EMAIL_TAKEN_MESSAGE)
    _require_ok(response)
    try:
        return UUID(str(response.json()["id"]))
    except (ValueError, KeyError, TypeError) as exc:
        raise AuthProviderError(FAILED_MESSAGE) from exc


def update_password(user_id: UUID, password: str) -> None:
    """Sets a new password for an auth user."""
    _require_ok(_call("PUT", f"/users/{user_id}", {"password": password}))


def set_banned(user_id: UUID, banned: bool) -> None:
    """Bans (cannot sign in or refresh a session) or unbans an auth user."""
    _require_ok(
        _call("PUT", f"/users/{user_id}", {"ban_duration": BAN_FOREVER if banned else BAN_NONE})
    )


def delete_user(user_id: UUID) -> None:
    """Deletes an auth user. One that is already gone is not an error."""
    _require_ok(_call("DELETE", f"/users/{user_id}"), missing_ok=True)
