"""The values of a text: numbers, dates, times, versions, identifiers, names, URLs, and code."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ctw.facts.text import Text, blank, contains, line_of
from ctw.languages import ALL, by_code
from ctw.languages.shared import UNITS


def alternatives(field: str) -> str:
    """The words of all languages for a field of FactProfile. A text can quote another language."""
    return "|".join(getattr(language.facts, field) for language in ALL)


DEFAULT_IDENTIFIER = r"\b[A-Z][A-Z0-9]{1,9}-\d+\b"
CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP"}
ROMAN = re.compile(r"(?=[IVX]{2,}$)X{0,3}(?:IX|IV|V?I{0,3})")
NUMBER_RE = re.compile(
    r"(?<![\w.,-])(?P<currency>[$€£])?\s?(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?![\d,]*\d)(?:(?P<gap>[ -]?)(?P<unit>%|[^\W\d_]+))?"
)
HEADING_NUMBER_RE = re.compile(r"^\s{0,3}#{1,6}\s+\d{1,2}(?:\.\d{1,2})*\.?(?=\s)", re.M)
CODE_RANGE_RE = re.compile(r"^([a-z][\w.]*-)(\d+)\s*(?:…|\.\.\.?|–)\s*(\d+)((?:\s*,\s*\d+)*)$")
CURRENCY_WORDS = {word: code for language in ALL for word, code in language.facts.currency_words.items()}
NOT_NAMES = frozenset().union(*(language.facts.not_names for language in ALL))
# References to sections of the document itself: "Section 4.2", "Sections 1, 4.4, and 6", "§3"
SECTION_REF_RE = re.compile(
    rf"(?:§+\s*|\b(?:{alternatives('section_words')})\s+)\d{{1,2}}(?:\.\d{{1,2}})*"
    rf"(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:{alternatives('section_joiners')})\s+|\s*[–-]\s*|\s*,?\s*§\s*)\d{{1,2}}(?:\.\d{{1,2}})*(?![\d-]))*"
)
DATE_RANGE_RE = re.compile(
    r"\b(\d{4})-(\d{2})-(\d{2})\s*(?:/|…|\.\.\.?|–|→|->|"
    rf"\b(?:{alternatives('range_words')})\b)\s*(?:(\d{{2}})-)?(\d{{2}})\b(?!-)"
)


@dataclass
class Token:
    kind: str  # number, version, date, time, identifier, name, url, code
    key: str
    text: str
    line: int
    value: float | None = None
    unit: str | None = None
    hidden: bool = False  # A number inside code. It can match, but it is not reported alone.


def parse_number(text: str) -> float:
    return float(text.replace(",", ""))


def number_key(value: float, unit: str | None) -> str:
    number = f"{value:g}" if value != int(value) else str(int(value))
    return f"{number} {unit}" if unit else number


def extract_tokens(text: Text, identifier_pattern: str | None) -> list[Token]:
    tokens: list[Token] = []
    prose = text.prose

    for number, line in text.code_lines:
        tokens.append(Token("code", " ".join(line.split()).lower(), line, number))

    def take(kind: str, regex: re.Pattern, key_of) -> None:
        nonlocal prose
        for match in list(regex.finditer(prose)):
            key = key_of(match)
            if key:
                found = " ".join(match.group(0).split()) if kind == "date" else match.group(0)
                tokens.append(Token(kind, key, found, line_of(prose, match.start())))
            if key or kind != "name":
                prose = blank(prose, match.start(), match.end())

    take("code", re.compile(r"(`+)([^`\n]+?)\1"), code_key)
    take("url", re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s)<>\]\"'`|]+"), lambda m: m.group(0).rstrip(".,").lower())
    # References to sections of the document itself ("Section 4.2", "Sections 1, 4.4, and 6", "§3") are not facts.
    for regex in (SECTION_REF_RE, HEADING_NUMBER_RE):
        for match in list(regex.finditer(prose)):
            prose = blank(prose, match.start(), match.end())
    # A date range such as "2026-03-10/12" or "2026-03-10 … 04-02" also gives the second date.
    for match in list(DATE_RANGE_RE.finditer(prose)):
        year, month, day, month2, day2 = match.groups()
        second = f"{year}-{month2 or month}-{day2}"
        tokens.append(Token("date", second, second, line_of(prose, match.start()), hidden=True))
        prose = blank(prose, match.start(4) if month2 else match.start(5), match.end())
    take(
        "identifier",
        re.compile(identifier_pattern or DEFAULT_IDENTIFIER),
        lambda m: m.group(0),
    )
    take("date", re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m: m.group(0))
    for regex, date_of in by_code(text.language).facts.dates:
        take("date", regex, date_of)
    take(
        "time",
        re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?![\d:])"),
        lambda m: f"{int(m.group(1)):02d}:{m.group(2)}",
    )
    take(
        "version",
        re.compile(r"(?<![\w.])(?:v\d+(?:\.\d+)+|\d+\.\d+\.\d+)(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?(?![\w.]*\d)"),
        lambda m: m.group(0).lower().lstrip("v"),
    )
    take("name", re.compile(r"(?<![\w-])[A-Za-z][A-Za-z0-9]*(?![\w-])"), name_key)

    for token in list(tokens):
        if token.kind == "code":
            for number in numbers_in(token.text, lambda offset, line=token.line: line, text.language):
                number.hidden = True
                tokens.append(number)
            for key in expand_code(token.key):
                tokens.append(Token("code", key, token.text, token.line, hidden=True))
    tokens += numbers_in(prose, lambda offset: line_of(prose, offset), text.language)
    return tokens


def numbers_in(text: str, line_at, language: str = "en") -> list[Token]:
    """Numbers with an optional unit or currency. Bare single digits are not tokens."""
    tokens = []
    facts = by_code(language).facts
    for match in NUMBER_RE.finditer(text):
        value = parse_number(match.group("number"))
        unit = None
        if match.group("currency"):
            unit = CURRENCY[match.group("currency")]
        elif match.group("unit"):
            word = match.group("unit").lower()
            unit = facts.units.get(word) or CURRENCY_WORDS.get(word)
            if unit is None and match.group("gap") == "":
                continue  # A word with digits, for example "S3" or "2xx".
        if unit is None and value == int(value) and 0 <= value <= 9:
            continue  # Bare single digits are usually step numbers or list numbers.
        text_value = (match.group("currency") or "") + match.group("number")
        if unit and not match.group("currency"):
            text_value += match.group("gap") + match.group("unit")
        tokens.append(Token("number", number_key(value, unit), text_value, line_at(match.start()), value, unit))
    for match in facts.number_word_re.finditer(text):
        unit = facts.units.get((match.group(2) or match.group(3)).lower())
        if unit:
            value = float(facts.number_words[match.group(1).lower()])
            tokens.append(Token("number", number_key(value, unit), match.group(0), line_at(match.start()), value, unit))
    return tokens


def expand_code(key: str) -> list[str]:
    """Short forms in code: "app-2…7, 9" gives app-2 to app-7 and app-9.
    "stock.part/subpart" gives stock.part and stock.subpart."""
    match = CODE_RANGE_RE.match(key)
    if match:
        prefix, low, high, rest = match.groups()
        numbers = list(range(int(low), int(high) + 1)) if int(high) - int(low) < 100 else [int(low), int(high)]
        numbers += [int(n) for n in re.findall(r"\d+", rest)]
        return [f"{prefix}{n}" for n in numbers]
    parts = key.split("/")
    if len(parts) > 1 and all(re.fullmatch(r"[\w.-]+", part) for part in parts):
        first = parts[0]
        cut = max(first.rfind("."), first.rfind("_")) + 1
        prefix = first[:cut] if cut < len(first) else ""
        return [first] + [prefix + part for part in parts[1:]]
    return []


def code_key(match: re.Match) -> str:
    body = " ".join(match.group(2).split())
    if len(body) < 2 or not re.search(r"[A-Za-z0-9]", body):
        return ""
    return body.lower()


def name_key(match: re.Match) -> str:
    word = match.group(0)
    if sum(c.isupper() for c in word) < 2 or word in NOT_NAMES or ROMAN.fullmatch(word) or word.lower() in UNITS:
        return ""
    return word


def token_in(token: Token, tokens: list[Token], search: str) -> bool:
    """True if the token is in the other text."""
    if token.kind == "number":
        return number_in(token, tokens, search)
    if any(other.kind == token.kind and other.key == token.key for other in tokens):
        return True
    return code_in(token, tokens, search) if token.kind == "code" else contains(search, token.text)


def number_in(token: Token, tokens: list[Token], search: str) -> bool:
    for other in tokens:
        if other.kind == "number" and other.value == token.value:
            if token.unit is None or other.unit is None or token.unit == other.unit:
                return True
    # The other text can have the number without a unit, for example "5" in a table cell.
    value = token.value or 0.0
    forms = {f"{value:g}", f"{value:,g}"} if value != int(value) else {str(int(value)), f"{int(value):,}"}
    return any(re.search(rf"(?<![\w.,-]){re.escape(form)}(?![\w-]|[.,]\d)", search) for form in forms)


def code_in(token: Token, tokens: list[Token], search: str) -> bool:
    # A placeholder such as <file> in the other text matches any value.
    for other in tokens:
        if other.kind == "code" and re.search(r"<[^<>\s]+>", other.key):
            pattern = r"\S+".join(re.escape(part) for part in re.split(r"<[^<>\s]+>", other.key))
            if re.fullmatch(pattern, token.key):
                return True
    if contains(search, token.key):
        return True
    # A short form such as "app-2…7" or "stock.a/b" is present when all its parts are present.
    parts_of_short_form = expand_code(token.key)
    if parts_of_short_form and all(
        any(other.kind == "code" and other.key == part for other in tokens) or contains(search, part)
        for part in parts_of_short_form
    ):
        return True
    # A short command can be in parts: "the `--csv-delimiter` option of the `export` command".
    parts = token.key.split()
    return 1 < len(parts) <= 3 and all(contains(search, part) for part in parts)
