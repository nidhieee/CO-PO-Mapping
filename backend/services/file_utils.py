"""Small shared helpers for building Document rows.

No binary content is ever persisted — only metadata (hash, size, mime
type) about the uploaded file. See models/document.py.
"""

import hashlib

_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
}


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def guess_mime_type(filename: str) -> str:
    lower = filename.lower()
    for ext, mime in _MIME_BY_EXTENSION.items():
        if lower.endswith(ext):
            return mime
    return "application/octet-stream"
