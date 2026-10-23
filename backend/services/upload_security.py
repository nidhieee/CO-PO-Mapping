"""Upload hardening and security checks (T5.1).

Fixes S-04 (rate limits and concurrency caps) and S-05 (file signature
checks, uncompressed size caps for .xlsx, PDF page caps, filename
sanitisation, time limits).
"""

import io
import re
import threading
import time
import zipfile
from collections import defaultdict
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import config
from models.job import ACTIVE_STATUSES, Job
from models.user import User
from services.errors import (
    ParsingFailureError,
    PayloadTooLargeError,
    RateLimitExceededError,
    UnsupportedFileTypeError,
)
from shared.pdf_utils import pdf_text_problem

# What a teacher sees for a PDF that cannot be extracted (M3.6, B-24)
PDF_PROBLEM_MESSAGES = {
    "encrypted": "This PDF is password-protected. Upload a copy without a password.",
    "no_text": "This PDF has no readable text (it may be a scanned image). Upload a PDF with selectable text.",
    "unreadable": "This PDF could not be read. Check the file and upload it again.",
}

# ── 1. File signature & content validation ───────────────────────────────────

def validate_pdf_upload(content: bytes) -> None:
    """Verifies that an uploaded document is a PDF and within page limits.

    - Must start with %PDF- signature (415 if not).
    - Page count must not exceed MAX_PDF_PAGES (default 30) (413 if exceeded).
    """
    if not content.startswith(b"%PDF-"):
        raise UnsupportedFileTypeError("Only PDF files are accepted.")

    pages = count_pdf_pages(content)
    max_pages = config.get_max_pdf_pages()
    if pages > max_pages:
        raise PayloadTooLargeError(f"PDF exceeds the {max_pages} page limit.")
    # Before a job is queued: a scanned, encrypted or corrupt PDF fails now (M3.6)
    require_readable_pdf(content)


def require_readable_pdf(content: bytes) -> None:
    """422 with a clear message for a PDF that is password-protected, has no
    readable text (a scan) or cannot be opened (M3.6, B-24). Called at upload
    and again in the worker before any LLM call."""
    problem = pdf_text_problem(content)
    if problem:
        raise ParsingFailureError(PDF_PROBLEM_MESSAGES[problem])


def count_pdf_pages(content: bytes) -> int:
    """Cheaply counts pages in a PDF using pdfplumber / pypdf.

    Falls back to regex scanning /Type /Page for test fixtures or stub PDFs.
    """
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            return len(pdf.pages)
    except Exception:
        pass

    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(content))
        return len(reader.pages)
    except Exception:
        pass

    matches = len(re.findall(rb"/Type\s*/Page\b", content))
    return max(matches, 1) if content.startswith(b"%PDF-") else 0


def validate_xlsx_upload(content: bytes) -> None:
    """Verifies that an uploaded spreadsheet is a valid .xlsx file and safe.

    - Must be a valid zip containing xl/workbook.xml (415 if not).
    - Total entries must not exceed 1000 (413 if exceeded).
    - Total uncompressed size must not exceed MAX_XLSX_UNCOMPRESSED_MB (default 50 MB) (413).
    - No single entry may have a compression ratio > 100:1 (zip bomb guard) (413).
    """
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except Exception:
        raise UnsupportedFileTypeError("Only .xlsx files are accepted.")

    with zf:
        names = zf.namelist()
        if "xl/workbook.xml" not in names:
            raise UnsupportedFileTypeError("Only .xlsx files are accepted.")

        infos = zf.infolist()
        if len(infos) > 1000:
            raise PayloadTooLargeError("Spreadsheet has too many entries (maximum 1000).")

        max_uncompressed_bytes = config.get_max_xlsx_uncompressed_mb() * 1024 * 1024
        total_uncompressed = 0

        for info in infos:
            total_uncompressed += info.file_size
            if info.compress_size > 0:
                ratio = info.file_size / info.compress_size
                if ratio > 100:
                    raise PayloadTooLargeError("Spreadsheet compression ratio exceeds the 100:1 safety limit.")
            elif info.file_size > 100 * 1024:
                raise PayloadTooLargeError("Spreadsheet compression ratio exceeds the 100:1 safety limit.")

        if total_uncompressed > max_uncompressed_bytes:
            raise PayloadTooLargeError(
                f"Uncompressed spreadsheet exceeds the {config.get_max_xlsx_uncompressed_mb()}MB limit."
            )


# ── 2. Filename sanitisation ────────────────────────────────────────────────

def sanitize_filename(filename: Optional[str], max_length: int = 200) -> str:
    """Sanitises an uploaded filename for display only:
    - Strips directory components (both / and \\)
    - Unquotes URL-encoded sequences (e.g. %00) and strips control characters (ASCII < 32 and 127)
    - Truncates to max_length (default 200)
    - Never used in filesystem paths (temp files use job IDs)
    """
    if not filename:
        return "uploaded_file"

    import urllib.parse
    unquoted = urllib.parse.unquote(filename)
    base = unquoted.replace("\\", "/").rstrip("/").split("/")[-1]
    clean = "".join(ch for ch in base if ord(ch) >= 32 and ord(ch) != 127)
    clean = clean.strip()[:max_length].strip()
    return clean or "uploaded_file"


# ── 3. Rate limiting per user ───────────────────────────────────────────────

_upload_timestamps: dict[UUID, list[float]] = defaultdict(list)
_rate_limit_lock = threading.Lock()


def check_upload_rate_limit(user_id: UUID) -> None:
    """Limits uploads to UPLOADS_PER_MINUTE (default 10) per user in a rolling 60s window."""
    max_per_minute = config.get_uploads_per_minute()
    now = time.monotonic()
    cutoff = now - 60.0
    with _rate_limit_lock:
        timestamps = _upload_timestamps[user_id]
        _upload_timestamps[user_id] = [t for t in timestamps if t > cutoff]
        if len(_upload_timestamps[user_id]) >= max_per_minute:
            raise RateLimitExceededError("Too many uploads, please wait a minute.")
        _upload_timestamps[user_id].append(now)


def check_active_jobs_limit(db: Session, user: User) -> None:
    """Enforces MAX_ACTIVE_JOBS_PER_USER (default 3) concurrent queued/running jobs."""
    max_active = config.get_max_active_jobs_per_user()
    active_count = db.scalar(
        select(func.count(Job.id))
        .where(Job.owner_id == user.id, Job.status.in_(ACTIVE_STATUSES))
    ) or 0
    if active_count >= max_active:
        raise RateLimitExceededError(f"You already have {max_active} extractions running.")


def reset_rate_limits() -> None:
    """Clears in-memory rate limits (for tests)."""
    with _rate_limit_lock:
        _upload_timestamps.clear()
