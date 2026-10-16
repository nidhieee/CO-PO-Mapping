"""Small shared helpers for building Document rows.

No binary content is ever persisted — only metadata (hash, size, mime
type) about the uploaded file. See models/document.py.
"""

import hashlib

from fastapi import UploadFile

import config
from services.errors import PayloadTooLargeError

_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
}

_READ_CHUNK_BYTES = 1024 * 1024


async def read_upload_limited(file: UploadFile, max_bytes: int | None = None) -> bytes:
    """Reads an UploadFile's content in chunks, rejecting it as soon as
    `max_bytes` is crossed rather than buffering an arbitrarily large file
    in memory before checking its size."""
    effective_max = max_bytes if max_bytes is not None else config.get_max_upload_mb() * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > effective_max:
            raise PayloadTooLargeError(
                f"Uploaded file exceeds the {effective_max // (1024 * 1024)}MB size limit."
            )
        chunks.append(chunk)
    return b"".join(chunks)


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def guess_mime_type(filename: str) -> str:
    lower = filename.lower()
    for ext, mime in _MIME_BY_EXTENSION.items():
        if lower.endswith(ext):
            return mime
    return "application/octet-stream"


_STRENGTH_LETTER_TO_INT = {"L": 1, "M": 2, "H": 3}


def normalize_strength(value) -> int | None:
    """Normalizes a CO-PO/CO-PSO mapping strength to 1 (low), 2 (medium), or
    3 (high). The CP LLM pipeline is instructed to emit integers, but source
    documents (and therefore occasional non-compliant LLM output) may use
    "H"/"M"/"L" letters instead — both notations are accepted here so every
    caller (persistence, report rendering) agrees on one representation.
    Returns None if `value` doesn't map to any recognized strength.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value in (1, 2, 3) else None
    if isinstance(value, float):
        return int(value) if value.is_integer() and int(value) in (1, 2, 3) else None
    text = str(value).strip().upper()
    if text in _STRENGTH_LETTER_TO_INT:
        return _STRENGTH_LETTER_TO_INT[text]
    try:
        as_int = int(text)
    except ValueError:
        return None
    return as_int if as_int in (1, 2, 3) else None
