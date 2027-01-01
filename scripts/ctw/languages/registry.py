"""All languages, and the language of a document."""

from __future__ import annotations

import re

from ctw.languages.base import Language
from ctw.languages.english import ENGLISH
from ctw.languages.german import GERMAN
from ctw.languages.spanish import SPANISH
from ctw.markdown import fences

# English is the default. To add a language, write its module and add it here.
ALL: tuple[Language, ...] = (ENGLISH, SPANISH, GERMAN)
LANGUAGES = tuple(language.code for language in ALL)
LANGUAGE_NAMES = {language.code: language.name for language in ALL}
LANGUAGE_MARKER_RE = re.compile(rf"<!--\s*ctw-language:\s*({'|'.join(LANGUAGES)})\s*-->")
MIN_HITS = 3  # Function words. A shorter text counts as English, the default.


def by_code(code: str) -> Language:
    return next(language for language in ALL if language.code == code)


def _without_code(text: str) -> str:
    lines = text.split("\n")
    for fence in reversed(fences(lines)):
        if fence.last is not None:
            lines[fence.first : fence.last + 1] = [" "]
    return re.sub(r"`[^`\n]*`", " ", "\n".join(lines))


def language_marker(text: str) -> str | None:
    """The language of the marker <!-- ctw-language: es -->. A marker in code is not a marker."""
    marker = LANGUAGE_MARKER_RE.search(_without_code(text))
    return marker.group(1) if marker else None


def detect_language(text: str) -> str:
    """The code of the language whose function words are the most frequent, else "en". Code and URLs do not count.

    A marker <!-- ctw-language: es --> decides first."""
    marker = language_marker(text)
    if marker:
        return marker
    prose = re.sub(r"\b[a-zA-Z][\w+.-]*://\S+|<!--.*?-->", " ", _without_code(text), flags=re.S)
    words = [word.lower() for word in re.findall(r"[^\W\d_]+", prose)]

    def count(known: set[str]) -> int:
        return sum(word in known for word in words)

    scores = {
        language.code: (count(language.function_words), count(ENGLISH.function_words - language.also_english))
        for language in ALL if language is not ENGLISH
    }
    best = max(scores, key=lambda language: scores[language][0])
    hits, english = scores[best]
    return best if hits >= MIN_HITS and hits > 2 * english else "en"


def document_language(text: str, option: str | None = None, configured: str | None = None) -> str:
    """The language of a document. The first that is present decides: the option of the command, the marker of the
    document, the key "language" of the project configuration, the words of the text."""
    return option or language_marker(text) or configured or detect_language(text)
