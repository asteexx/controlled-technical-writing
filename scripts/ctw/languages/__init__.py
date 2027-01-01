"""The languages of the documents. Each language has one module with its data, its word forms, and its rules."""

from ctw.languages.registry import (
    ALL,
    LANGUAGE_NAMES,
    LANGUAGES,
    by_code,
    detect_language,
    document_language,
    language_marker,
)
from ctw.languages.shared import strip_accents

__all__ = [
    "ALL",
    "LANGUAGES",
    "LANGUAGE_NAMES",
    "by_code",
    "detect_language",
    "document_language",
    "language_marker",
    "strip_accents",
]
