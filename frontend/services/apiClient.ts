/**
 * Core fetch wrapper for the FastAPI backend (`backend/main.py`, mounted at
 * `/api/v1`). Every domain service module (courses.ts, classes.ts, ...)
 * builds on the helpers here rather than calling `fetch` directly.
 *
 * Every request carries the signed-in user's Supabase access token
 * (`Authorization: Bearer ...`). A 401 gets one retry with a refreshed
 * token; if the backend still refuses, the user is signed out and sent to
 * /login.
 */

import { PROFILE_PATH } from "@/lib/routes";
import { endSessionAndGoToLogin, getAccessToken, refreshAccessToken } from "./session";

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  type: string;
  /** `error.details` of the response, when the backend sent one (e.g. the
   * validation errors that refused a verify). */
  details: unknown;

  constructor(status: number, type: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.type = type;
    this.details = details;
  }
}

function bearer(token: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** `fetch` with the access token attached; handles an expired or refused session. */
async function authorizedFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const send = (token: string | null) =>
    fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { ...bearer(token), ...(init.headers || {}) },
    });

  let response: Response;
  try {
    response = await send(await getAccessToken());
    if (response.status === 401) {
      const refreshed = await refreshAccessToken();
      if (refreshed) response = await send(refreshed);
    }
  } catch {
    throw new ApiError(0, "NetworkError", "Could not reach the server. Contact the Admin");
  }

  if (response.status === 401) {
    void endSessionAndGoToLogin();
    throw new ApiError(401, "Unauthorized", "Your session has ended. Please sign in again.");
  }
  return response;
}

async function parseErrorResponse(response: Response, fallback?: string): Promise<ApiError> {
  let type = "HTTPError";
  let message = fallback ?? `Request failed with status ${response.status}`;
  let details: unknown;
  try {
    const body = await response.json();
    if (body?.error?.message) {
      message = body.error.message;
      type = body.error.type || type;
      details = body.error.details;
    } else if (body?.detail) {
      // FastAPI's default HTTPException shape ...
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail) && body.detail.length > 0) {
        // FastAPI validation error array (422)
        const err = body.detail[0];
        const field = err.loc[err.loc.length - 1];
        message = `Invalid ${field}: ${err.msg}`;
      }
    }
  } catch {
    // Response body wasn't JSON — keep the generic message.
  }
  return new ApiError(response.status, type, message, details);
}

/** The backend's 403 for a user who still has a temporary password: every
 * route but /me is closed until they have set their own. */
export function isPasswordChangeRequired(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403 && err.type === "PasswordChangeRequiredError";
}

/** Sends the browser to the profile page's required "Set a new password"
 * form. A full page load, so the app re-reads who the user is (an admin may
 * have reset their password while they were signed in). */
function goToRequiredPasswordChange(): void {
  if (typeof window !== "undefined" && window.location.pathname !== PROFILE_PATH) {
    window.location.assign(PROFILE_PATH);
  }
}

async function failed(response: Response, fallback?: string): Promise<ApiError> {
  const error = await parseErrorResponse(response, fallback);
  if (isPasswordChangeRequired(error)) goToRequiredPasswordChange();
  return error;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await authorizedFetch(path, init);

  if (!response.ok) {
    throw await failed(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

export function apiPatch<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function apiPut<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

/** DELETE; `T` for the few deletes that answer with a body. */
export function apiDelete<T = void>(path: string): Promise<T> {
  return request<T>(path, { method: "DELETE" });
}

export function apiUpload<T>(path: string, file: File, fileFieldName = "file"): Promise<T> {
  const formData = new FormData();
  formData.append(fileFieldName, file);
  return request<T>(path, { method: "POST", body: formData });
}

/** A binary download with the file name the backend chose
 * (`Content-Disposition: attachment; filename="…"`), or null without one.
 * Same base URL and token as every other call (never a relative `/api/…`
 * URL: that would go to the Next.js server, NEW-25). A failure carries the
 * backend's message, else "Download failed (HTTP <status>)". */
export async function apiGetFile(path: string): Promise<{ blob: Blob; filename: string | null }> {
  const response = await authorizedFetch(path);
  if (!response.ok) {
    throw await failed(response, `Download failed (HTTP ${response.status})`);
  }
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  return { blob: await response.blob(), filename: match ? match[1] : null };
}

/** Downloads a file from the backend and saves it under the backend's file
 * name (`fallbackName` when it sends none). Returns the name used. Every
 * download in the app goes through here (M2.7a). */
export async function apiDownload(path: string, fallbackName: string): Promise<string> {
  const { blob, filename } = await apiGetFile(path);
  const name = filename || fallbackName;
  saveBlob(blob, name);
  return name;
}

/** Saves a Blob as a file in the browser's downloads. */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** HTTP 503 "Database unavailable, please try again": the database could not
 * be reached. Shown with a Retry button instead of loading skeletons. */
export function isDatabaseUnavailable(err: unknown): boolean {
  return err instanceof ApiError && err.status === 503 && err.type === "DatabaseUnavailableError";
}

/** HTTP 503 from an extraction endpoint: Ollama is not running, or the model
 * is missing. The message says what to do; the same request can be retried. */
export function isAiUnavailable(err: unknown): boolean {
  return err instanceof ApiError && err.status === 503;
}
