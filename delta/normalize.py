"""Normalisation for merge keys and display values."""

from __future__ import annotations

import re
import unicodedata

CREDENTIALS = re.compile(r",?\s*\b(mba|phd|dr)\b\.?", re.IGNORECASE)
AREA_SUFFIX = re.compile(r"\s+(metropolitan area|bay area|area|region)$", re.IGNORECASE)


def norm_url(url: str | None) -> str:
    """LinkedIn URL as a merge key: lowercase, no scheme, www., query or trailing slash."""
    url = (url or "").strip().lower().split("?")[0].split("#")[0].rstrip("/")
    return re.sub(r"^https?://(www\.)?", "", url)


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def clean_name(first: str, last: str = "") -> str:
    """Display name without emoji or credentials; shouted words in title case."""
    name = CREDENTIALS.sub(" ", f"{first} {last}")
    name = "".join(ch for ch in name if ch.isalpha() or ch in " -'.,")
    words = [w.title() if w.isupper() and len(w) > 1 else w for w in name.split()]
    return " ".join(words).strip(" ,")


def norm_name(name: str | None) -> str:
    """Name as a match key: no accents, case, credentials or punctuation."""
    name = CREDENTIALS.sub(" ", strip_accents(name or "").lower())
    return " ".join(re.sub(r"[^a-z ]", " ", name).split())


def norm_email(email: str | None) -> str:
    """Email as a match key only: lowercase and transliterated. Never shown or repaired."""
    return strip_accents((email or "").strip().lower())


def norm_location(location: str | None) -> str:
    """City for comparison: 'Berlin Metropolitan Area' and 'Berlin, Germany' are both 'berlin'."""
    city = (location or "").split(",")[0].strip()
    return AREA_SUFFIX.sub("", city).lower()
