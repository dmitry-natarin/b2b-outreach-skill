"""Pure, deterministic normalizers. They never change a source row in place."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse


EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SPACE_PATTERN = re.compile(r"\s+")


def clean_text(value: object) -> str:
    """Return Unicode-normalized, whitespace-collapsed text."""
    if value is None:
        return ""
    return SPACE_PATTERN.sub(" ", unicodedata.normalize("NFKC", str(value)).strip())


def normalize_company_name(value: object) -> str:
    return clean_text(value).casefold()


def normalize_person_name(value: object) -> str:
    return clean_text(value).casefold()


def normalize_title(value: object) -> str:
    return clean_text(value).casefold()


def normalize_domain(value: object) -> str:
    candidate = clean_text(value).casefold()
    if not candidate:
        return ""
    if "@" in candidate:
        candidate = candidate.rsplit("@", 1)[1]
    candidate = candidate.split("/", 1)[0].rstrip(".")
    if candidate.startswith("www."):
        candidate = candidate[4:]
    try:
        return candidate.encode("idna").decode("ascii")
    except UnicodeError:
        return candidate


def normalize_url(value: object) -> str:
    candidate = clean_text(value)
    if not candidate:
        return ""
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    parsed = urlparse(candidate)
    if not parsed.netloc:
        return ""
    host = normalize_domain(parsed.netloc)
    path = parsed.path.rstrip("/")
    return f"{parsed.scheme.lower()}://{host}{path}"


def normalize_email(value: object) -> str:
    candidate = clean_text(value).casefold()
    if candidate.count("@") != 1:
        return ""
    local, domain = candidate.rsplit("@", 1)
    normalized_domain = normalize_domain(domain)
    return f"{local}@{normalized_domain}" if local and normalized_domain else ""


def email_syntax_status(value: object) -> str:
    normalized = normalize_email(value)
    if not normalized:
        return "UNKNOWN" if not clean_text(value) else "INVALID"
    return "UNKNOWN" if EMAIL_PATTERN.fullmatch(normalized) else "INVALID"
