#!/usr/bin/env python3
"""Compare the facts of the source texts with the facts of an output document.

Usage:
    python scripts/check_facts.py --source SOURCE [SOURCE ...] --output DOCUMENT
                                  [--ledger FILE] [--config PATH] [--format text|json]
                                  [--tokens-only] [--language auto|en|es|de]

Exit codes:
    0  No errors (warnings are possible).
    1  One or more errors in the fact ledger.
    2  The command, a file, the ledger, or the configuration is not correct.

Checks:
    1. Tokens: numbers with units, versions, dates, times, identifiers, names with two or more
       capital letters, URLs, and code. The script finds them in the sources and in the output.
    2. A token in the output that is not in the sources is a possible invented fact (warning),
       unless a ledger record with the status "calculated", or with the source "user" or
       "general", has the value.
    3. A token in the sources that is not in the output is a possible lost fact (warning),
       unless a ledger record with the status "omitted" has the value.
    4. Sentences: an output sentence whose content words are mostly not in the sources is a
       possible unsupported statement. A source sentence whose content words are mostly not in
       the output is a possible lost statement. Both are warnings. --tokens-only turns this off.
    5. Ledger: a "calculated" record without a basis and an "omitted" record without a reason
       are errors. A "used" record whose values are not in the output is a warning.

The script finds the language of each text (English, Spanish, or German). It reads Spanish and German dates
("12 de noviembre de 2026", "12. November 2026"), units, and numbers ("1.800", "1 800", "99,9 %"). In German, it also
reads the parts of a compound: "API-Schlüssel" has the name "API". If a source and the output have different
languages, the script compares only the tokens. It does not compare the sentences and the length.

The findings are possible problems, not proof. The writer examines each finding.
The ledger format is in references/fact-ledger.md. Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import languages  # noqa: E402
from lint_text import UsageError, find_config, load_config  # noqa: E402

LEDGER_KINDS = {"number", "name", "version", "date", "owner", "decision", "other"}
LEDGER_STATUSES = {"used", "omitted", "calculated"}
LEDGER_FIELDS = {"id", "text", "kind", "values", "source", "status", "reason", "basis", "label", "answers"}
DEFAULT_IDENTIFIER = r"\b[A-Z][A-Z0-9]{1,9}-\d+\b"
SUPPORT_THRESHOLD = 0.5
# A condition and its action are one fact. They must have more support in one place of the sources.
CONDITION_THRESHOLD = 0.75
CONDITION_RE = re.compile(r"^\W*(if|when|unless|in case|si|cuando|a menos que|salvo que|en caso de|wenn|falls|sobald|sofern)\b", re.IGNORECASE)
MIN_CONTENT_WORDS = 3
STEM_LENGTH = 6
STEM_LENGTH_DE = 9
WINDOW = 1  # Number of source sentences before and after a sentence that give its context.

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
MONTHS_ES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
MONTH_NAME_ES = r"(?:ene|feb|mar|abr|may|jun|jul|ago|sep|set|oct|nov|dic)[a-z]*\.?"
MONTHS_DE = {
    "jan": 1, "jän": 1, "feb": 2, "mär": 3, "apr": 4, "mai": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12,
}
MONTH_NAME_DE = r"(?:jan|jän|feb|mär|apr|mai|jun|jul|aug|sep|okt|nov|dez)[a-z]*\.?"
MONTH_NAME = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
    "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100,
}
# Spanish number words and units. They count only together with a unit, so the two languages do not collide.
# "Un" is not in the list: "un segundo servidor" is not a time.
NUMBER_WORDS.update({
    "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30,
    "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "noventa": 90, "cien": 100,
})
UNITS = {
    "ms": "ms", "millisecond": "ms", "milliseconds": "ms",
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s",
    "min": "min", "mins": "min", "minute": "min", "minutes": "min",
    "h": "h", "hr": "h", "hrs": "h", "hour": "h", "hours": "h",
    "d": "d", "day": "d", "days": "d",
    "week": "week", "weeks": "week", "month": "month", "months": "month",
    "year": "year", "years": "year", "yr": "year", "yrs": "year",
    "%": "%", "percent": "%",
    "b": "B", "kb": "KB", "mb": "MB", "gb": "GB", "tb": "TB", "pb": "PB",
    "kib": "KiB", "mib": "MiB", "gib": "GiB", "tib": "TiB",
    "times": "x", "x": "x",
    "ghz": "GHz", "mhz": "MHz", "khz": "kHz", "hz": "Hz",
    "rps": "rps", "qps": "qps", "rpm": "rpm",
    "kbps": "kbps", "mbps": "Mbps", "gbps": "Gbps",
}
UNITS.update({
    "milisegundo": "ms", "milisegundos": "ms", "segundo": "s", "segundos": "s", "seg": "s",
    "minuto": "min", "minutos": "min", "hora": "h", "horas": "h", "día": "d", "días": "d",
    "semana": "week", "semanas": "week", "mes": "month", "meses": "month", "año": "year", "años": "year",
    "veces": "x",
})
# German number words and units. They count only in a German text, because "tag" is also an English word.
NUMBER_WORDS_DE = {
    "ein": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7,
    "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "fünfzehn": 15, "zwanzig": 20, "dreißig": 30, "vierzig": 40,
    "fünfzig": 50, "sechzig": 60, "neunzig": 90, "hundert": 100,
}
UNITS_DE = {
    **UNITS, "millisekunde": "ms", "millisekunden": "ms", "sekunde": "s", "sekunden": "s", "sek": "s", "minuten": "min",
    "stunde": "h", "stunden": "h", "std": "h", "tag": "d", "tage": "d", "tagen": "d", "tages": "d", "woche": "week", "wochen": "week",
    "monat": "month", "monate": "month", "monaten": "month", "jahr": "year", "jahre": "year", "jahren": "year", "prozent": "%", "mal": "x",
}
CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP"}
CURRENCY_WORDS = {"usd": "USD", "eur": "EUR", "gbp": "GBP", "dollars": "USD", "euros": "EUR",
                  "euro": "EUR", "dólares": "USD", "libras": "GBP"}
NOT_NAMES = {
    "WARNING", "CAUTION", "DANGER", "NOTE", "NOTICE", "IMPORTANT", "TIP", "TODO",
    "MUST", "SHOULD", "MAY", "SHALL", "REQUIRED", "RECOMMENDED", "OPTIONAL", "NOT",
    "ADVERTENCIA", "PRECAUCIÓN", "PELIGRO", "ATENCIÓN", "NOTA", "IMPORTANTE", "AVISO", "CONSEJO",
    "WARNUNG", "VORSICHT", "GEFAHR", "ACHTUNG", "HINWEIS", "WICHTIG", "TIPP", "OFFEN",
    "MUSS", "DARF", "SOLL", "SOLLTE", "KANN", "NICHT", "ERFORDERLICH", "EMPFOHLEN",
    "DEBE", "DEBEN", "DEBERÍA", "DEBERÍAN", "PUEDE", "PUEDEN", "NO", "PENDIENTE",
}
RELATIVE_DATES = re.compile(
    r"\b(yesterday|today|tomorrow|tonight|this morning|last (?:night|week|month|year)|"
    r"next (?:week|month|year)|\d+ (?:days|weeks|months) ago|"
    r"ayer|anoche|hoy|esta (?:mañana|tarde|noche)|(?:la|el) (?:semana|mes|año) (?:pasad[oa]|próxim[oa]|que viene)|"
    r"hace \d+ (?:días|semanas|meses)|"
    r"gestern|vorgestern|heute|übermorgen|(?:letzte|vorige|nächste)[nrs]? (?:Nacht|Woche|Monat|Jahr)|vor \d+ (?:Tagen|Wochen|Monaten))\b",
    re.IGNORECASE,
)

STOPWORDS = set(
    """a about above after again against all also am an and any are as at be because been before being
    below between both but by can cannot could did do does doing done down during each either else
    few for from further had has have having he her here hers him his how however i if in into is it its
    itself just me more most much my no nor not now of off on once only or other our ours out over own
    same she so some such than that the their theirs them then there these they this those through to
    too under until up upon us very was we were what when where whether which while who whom why will
    with within without would yes yet you your yours
    must should may might shall need needs needed use used uses using make makes made get gets
    following follow follows example examples step steps section sections table tables value values
    item items note notes see also see this one two three first second next last new old
    document documents text page way thing things part parts case cases type types time times
    run runs ran running do does""".split()
)
# Without accents, because content_words removes them.
STOPWORDS_ES = set(
    """ademas ahora algo algun alguna algunas alguno algunos alli ambos ante antes aqui asi aun aunque bajo bien
    cada como con contra cual cuales cualquier cuando cuanto debe deben debera del desde despues donde durante
    ella ellas ellos entonces entre era eran esa esas ese eso esos esta estan estar estas este esto estos fue
    fueron habia han hace hacer haga hasta hay las les los luego mas menos mientras mismo misma mucho muy nada
    ningun ninguna nos nosotros nuestro otra otras otro otros para pero poco por porque pueda puede pueden pues
    que quien sea sean ser sera seran segun ser siempre sin sino sobre solo son sus tal tambien tan tanto tiene
    tienen toda todas todo todos tras una unas uno unos usa usan usar use usted vez ver
    apartado archivo caso casos documento ejemplo ejemplos elemento elementos item nota notas pagina parte partes
    paso pasos seccion siguiente siguientes tabla tablas texto tipo tipos valor valores
    primer primera primero segunda tercero ultimo ultima nuevo nueva dos tres""".split()
)

STOPWORDS_DE = set(
    """aber alle allem allen aller alles als also am an andere anderen auch auf aus bei beide beim bereits bis da dabei dadurch damit danach
    dann daran darauf daraus darf das dass dein deine dem den denn der des deshalb die dies diese dieser dieses diesem diesen doch dort durch
    durfen ein eine einem einen einer eines einige er erst es etwas euch falls fur gegen gibt haben hat hatte hier hinter ich ihm ihn ihnen ihr
    ihre ihrem ihren ihrer im immer in innerhalb ins ist ja jede jedem jeden jeder jedes jetzt kann kein keine keinen konnen mehr mit muss mussen nach
    nicht nichts noch nun nur ob oder ohne sein seine seinem seinen seiner seit sich sie sind so sobald soll sollen sollte sonst uber um und uns
    unser unsere unter vom von vor wann war waren warum was wegen weil welche welcher wenn wer werden wie wieder wir wird wo wurde wurden zu zum
    zur zwischen verwenden verwendet nutzen benutzen machen gehen geben
    abschnitt beispiel beispiele dokument fall falle folgend folgende folgenden hinweis punkt schritt schritte seite tabelle teil text wert werte
    erste ersten zweite dritte letzte neue neuen neuer neues zwei drei""".split()
)

FENCE_RE = re.compile(r"^(\s*(?:>\s*)*)(`{3,}|~{3,})\s*([\w-]*)")
QUOTE_PREFIX_RE = re.compile(r"^(\s*>\s?)+")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s")
LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
ROMAN = re.compile(r"(?=[IVX]{2,}$)X{0,3}(?:IX|IV|V?I{0,3})")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


@dataclass
class Token:
    kind: str  # number, version, date, time, identifier, name, url, code
    key: str
    text: str
    line: int
    value: float | None = None
    unit: str | None = None
    hidden: bool = False  # A number inside code. It can match, but it is not reported alone.


@dataclass
class Sentence:
    line: int
    text: str
    words: set[str]


@dataclass
class Record:
    id: str
    text: str
    kind: str
    values: list[str]
    source: str
    status: str
    reason: str = ""
    basis: str = ""
    keys: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    file: str = ""
    index: int = 0
    language: str = "en"


@dataclass
class Finding:
    file: str
    line: int
    severity: str
    check: str
    message: str
    match: str = ""
    suggestion: str = ""

    def as_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "severity": self.severity,
            "check": self.check,
            "message": self.message,
            "match": self.match,
            "suggestion": self.suggestion,
        }


# --------------------------------------------------------------------------------------------
# Text preparation
# --------------------------------------------------------------------------------------------


def blank(text: str, start: int, end: int) -> str:
    return text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


class Text:
    """A Markdown or plain text, with the code blocks separated from the prose."""

    def __init__(self, raw: str, language: str | None = None) -> None:
        text = raw.replace("\r\n", "\n").replace("\r", "\n")
        self.raw = text
        self.language = language or languages.detect_language(text)
        self.code_lines: list[tuple[int, str]] = []
        prose_lines = []
        fence = None
        language = ""
        for number, line in enumerate(text.split("\n"), start=1):
            match = FENCE_RE.match(line)
            if fence is None and match:
                fence = match.group(2)[0] * 3
                language = match.group(3).lower()
                prose_lines.append("")
                continue
            if fence is not None:
                if match and match.group(2).startswith(fence) and not match.group(3):
                    fence = None
                    prose_lines.append("")
                    continue
                body = QUOTE_PREFIX_RE.sub("", line).strip()
                if language == "mermaid":
                    prose_lines.append("")
                elif body and re.search(r"[A-Za-z0-9]", body) and not re.match(r"(#|//|--\s)", body):
                    self.code_lines.append((number, body))
                    prose_lines.append("")
                else:
                    prose_lines.append("")
                continue
            line = QUOTE_PREFIX_RE.sub(lambda m: " " * len(m.group(0)), line)
            prose_lines.append(LIST_MARKER_RE.sub(lambda m: " " * len(m.group(0)), line))
        prose = "\n".join(prose_lines)
        front = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", prose, re.S)
        if front:
            prose = blank(prose, 0, front.end())
        for match in re.finditer(r"<!--.*?-->", prose, re.S):
            prose = blank(prose, match.start(), match.end())
        if self.language in languages.NORMALIZE_PROSE:
            prose = languages.NORMALIZE_PROSE[self.language](prose)
            text = languages.NORMALIZE_PROSE[self.language](text)
        self.prose = prose
        self.search = normalize(text)


def normalize(text: str) -> str:
    """Lowercase text without code marks, quotation marks, and repeated white space."""
    text = re.sub(r"[`\"“”‘’*]", " ", text.lower())
    text = text.replace("\\", "/")
    return " " + " ".join(text.split()) + " "


def contains(search: str, fragment: str) -> bool:
    needle = " ".join(normalize(fragment).split())
    if not needle:
        return True
    if "<" in needle and ">" in needle:
        parts = re.split(r"<[^<>]+>", needle)
        pattern = r"\S+".join(re.escape(part) for part in parts)
        return re.search(pattern, search) is not None
    return re.search(r"(?<![\w.-])" + re.escape(needle) + r"(?![\w-])", search) is not None


# --------------------------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------------------------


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
    take(
        "date",
        re.compile(rf"\b({MONTH_NAME})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b"),
        lambda m: iso_date(m.group(3), m.group(1), m.group(2)),
    )
    take(
        "date",
        re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_NAME})\s+(\d{{4}})\b"),
        lambda m: iso_date(m.group(3), m.group(2), m.group(1)),
    )
    take(
        "date",
        re.compile(rf"\b(\d{{1,2}})(?:\.?º)?\s+de\s+({MONTH_NAME_ES})\s+(?:de\s+|del\s+)?(\d{{4}})\b", re.IGNORECASE),
        lambda m: iso_date(m.group(3), m.group(2), m.group(1), MONTHS_ES),
    )
    if text.language == "de":
        take(
            "date",
            re.compile(rf"\b(\d{{1,2}})\.?\s+({MONTH_NAME_DE})\s+(\d{{4}})\b", re.IGNORECASE),
            lambda m: iso_date(m.group(3), m.group(2), m.group(1), MONTHS_DE),
        )
        take(
            "date",
            re.compile(r"(?<![\w.])(0?[1-9]|[12]\d|3[01])\.\s?(0?[1-9]|1[0-2])\.\s?(\d{4})\b"),
            lambda m: f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}",
        )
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


NUMBER_RE = re.compile(
    r"(?<![\w.,-])(?P<currency>[$€£])?\s?(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?![\d,]*\d)(?:(?P<gap>[ -]?)(?P<unit>%|[^\W\d_]+))?"
)
NUMBER_WORD_RE = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")[ -]([^\W\d_]+)\b", re.IGNORECASE)
NUMBER_WORD_DE_RE = re.compile(r"\b(" + "|".join(NUMBER_WORDS_DE) + r")(?:[ -]([^\W\d_]+)|(?<!ein)(mal))\b", re.IGNORECASE)


def numbers_in(text: str, line_at, language: str = "en") -> list[Token]:
    """Numbers with an optional unit or currency. Bare single digits are not tokens."""
    tokens = []
    units = UNITS_DE if language == "de" else UNITS
    for match in NUMBER_RE.finditer(text):
        value = parse_number(match.group("number"))
        unit = None
        if match.group("currency"):
            unit = CURRENCY[match.group("currency")]
        elif match.group("unit"):
            word = match.group("unit").lower()
            unit = units.get(word) or CURRENCY_WORDS.get(word)
            if unit is None and match.group("gap") == "":
                continue  # A word with digits, for example "S3" or "2xx".
        if unit is None and value == int(value) and 0 <= value <= 9:
            continue  # Bare single digits are usually step numbers or list numbers.
        text_value = (match.group("currency") or "") + match.group("number")
        if unit and not match.group("currency"):
            text_value += match.group("gap") + match.group("unit")
        tokens.append(Token("number", number_key(value, unit), text_value, line_at(match.start()), value, unit))
    number_words, pattern = (NUMBER_WORDS_DE, NUMBER_WORD_DE_RE) if language == "de" else (NUMBER_WORDS, NUMBER_WORD_RE)
    for match in pattern.finditer(text):
        unit = units.get((match.group(2) or match.group(3)).lower())
        if unit:
            value = float(number_words[match.group(1).lower()])
            tokens.append(Token("number", number_key(value, unit), match.group(0), line_at(match.start()), value, unit))
    return tokens


SECTION_REF_RE = re.compile(
    r"(?:§+\s*|\b(?:[Ss]ections?|[Ss]ecci(?:ón|ones)|[Aa]partados?|[Aa]bschnitt(?:e|en|s)?|[Kk]apiteln?)\s+)\d{1,2}(?:\.\d{1,2})*"
    r"(?:(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to|y|o|a|und|oder|bis)\s+|\s*[–-]\s*|\s*,?\s*§\s*)\d{1,2}(?:\.\d{1,2})*(?![\d-]))*"
)
HEADING_NUMBER_RE = re.compile(r"^\s{0,3}#{1,6}\s+\d{1,2}(?:\.\d{1,2})*\.?(?=\s)", re.M)
DATE_RANGE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\s*(?:/|…|\.\.\.?|–|→|->|\b(?:to|al?|bis)\b)\s*(?:(\d{2})-)?(\d{2})\b(?!-)")
CODE_RANGE_RE = re.compile(r"^([a-z][\w.]*-)(\d+)\s*(?:…|\.\.\.?|–)\s*(\d+)((?:\s*,\s*\d+)*)$")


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


def iso_date(year: str, month: str, day: str, months: dict[str, int] = MONTHS) -> str:
    number = months.get(month[:3].lower())
    if number is None:
        return ""
    return f"{int(year):04d}-{number:02d}-{int(day):02d}"


def token_in(token: Token, tokens: list[Token], search: str) -> bool:
    """True if the token is in the other text."""
    if token.kind == "number":
        for other in tokens:
            if other.kind == "number" and other.value == token.value:
                if token.unit is None or other.unit is None or token.unit == other.unit:
                    return True
        # The other text can have the number without a unit, for example "5" in a table cell.
        value = token.value or 0.0
        forms = {f"{value:g}", f"{value:,g}"} if value != int(value) else {str(int(value)), f"{int(value):,}"}
        return any(re.search(rf"(?<![\w.,-]){re.escape(form)}(?![\w-]|[.,]\d)", search) for form in forms)
    if token.kind in ("date", "time", "version"):
        return any(other.kind == token.kind and other.key == token.key for other in tokens) or contains(search, token.text)
    if any(other.kind == token.kind and other.key == token.key for other in tokens):
        return True
    if token.kind == "code":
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
    return contains(search, token.text)


# --------------------------------------------------------------------------------------------
# Sentences
# --------------------------------------------------------------------------------------------


def stem(word: str) -> str:
    word = word.lower().strip("'-")
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("ied") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
        word = word[:-1]
    return word[:STEM_LENGTH]


def stem_spanish(word: str) -> str:
    """The word without accents, plural, and gender: "archivos" and "archivo" give "archiv"."""
    word = languages.strip_accents(word.lower())
    if len(word) > 4:
        word = re.sub(r"(?:es|[aeo]s?)$", "", word)
    return word[:STEM_LENGTH]


def stem_german(word: str) -> str:
    """The word without umlauts, endings, and the "ge" of a participle: "gelöschte" and "löschen" give "losch".

    The stem is longer than in the other languages, because compounds share their first letters: "Datenbank", "Datenbasis"."""
    word = languages.strip_accents(word.lower()).replace("ß", "ss")
    word = re.sub(r"^(ab|an|auf|aus|ein|her|herunter|hoch|nach|vor|weiter|zuruck|zusammen)?ge(?=\w{3,}t(?:e[nrsm]?)?$)", r"\1", word)
    for _ in range(2):  # "speichert" gives "speicher", and then "speich", as "speichern".
        if len(word) > 5:
            word = re.sub(r"(?:te[nrsm]?|ern|em|er|en|es|e|n|s|t)$", "", word)
    return word[:STEM_LENGTH_DE]


# The stop words, the stem function, and the units of the languages with letters that are not ASCII.
WORD_DATA = {"es": (STOPWORDS_ES, stem_spanish, UNITS), "de": (STOPWORDS_DE, stem_german, UNITS_DE)}


def content_words(text: str, language: str = "en") -> set[str]:
    words = set()
    if language in WORD_DATA:
        stopwords, stem_word, units = WORD_DATA[language]
        for word in re.findall(r"[^\W\d_]+", text):
            lower = word.lower()
            if lower in units and len(lower) > 1:
                words.add("unit:" + units[lower])
            elif len(lower) >= 3 and languages.strip_accents(lower) not in stopwords:
                words.add(stem_word(lower))
        return words
    for word in re.findall(r"[A-Za-z][A-Za-z'-]*", text):
        lower = word.lower().strip("'-")
        if lower in UNITS and len(lower) > 1:
            words.add("unit:" + UNITS[lower])
            continue
        if len(lower) < 3 or lower in STOPWORDS:
            continue
        words.add(stem(lower))
    return words


def split_sentences(text: Text) -> list[Sentence]:
    sentences: list[Sentence] = []
    table_header = True
    for number, raw in enumerate(text.prose.split("\n"), start=1):
        line = QUOTE_PREFIX_RE.sub("", raw).strip()
        if not line or HEADING_RE.match(line) or re.fullmatch(r"[-*_]{3,}", line):
            table_header = True
            continue
        if line.startswith("|"):
            if TABLE_SEPARATOR_RE.match(line):
                continue
            if table_header:
                table_header = False
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            row = " ".join(cell for cell in cells if cell)
            words = content_words(row, text.language)
            if words:
                sentences.append(Sentence(number, row, words))
            continue
        table_header = True
        line = LIST_MARKER_RE.sub("", line)
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        for part in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑÄÖÜ¿¡«»„\"`(])", line):
            words = content_words(part, text.language)
            if words:
                sentences.append(Sentence(number, part.strip(), words))
    return sentences


def support(words: set[str], pool: set[str]) -> float:
    return len(words & pool) / len(words) if words else 1.0


# --------------------------------------------------------------------------------------------
# Ledger
# --------------------------------------------------------------------------------------------


def load_ledger(path: Path, identifier_pattern: str | None) -> list[Record]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read ledger {path}: {exc}") from exc
    texts = data.get("facts") if isinstance(data, dict) and isinstance(data.get("facts"), list) else []
    language = languages.detect_language(" ".join(str(f.get("text", "")) for f in texts if isinstance(f, dict)))
    facts = data.get("facts") if isinstance(data, dict) else None
    if not isinstance(facts, list):
        raise UsageError(f"ledger {path} must be a JSON object with a list \"facts\"")
    records = []
    seen: set[str] = set()
    for index, entry in enumerate(facts, start=1):
        where = f"ledger {path}, record {index}"
        if not isinstance(entry, dict):
            raise UsageError(f"{where}: a record must be a JSON object")
        unknown = set(entry) - LEDGER_FIELDS
        if unknown:
            raise UsageError(f"{where}: unknown fields: {', '.join(sorted(unknown))}")
        for name in ("id", "text", "kind", "values", "source", "status"):
            if name not in entry:
                raise UsageError(f"{where}: the field \"{name}\" is missing")
        if entry["kind"] not in LEDGER_KINDS:
            raise UsageError(f"{where}: \"kind\" must be one of {', '.join(sorted(LEDGER_KINDS))}")
        if entry["status"] not in LEDGER_STATUSES:
            raise UsageError(f"{where}: \"status\" must be one of {', '.join(sorted(LEDGER_STATUSES))}")
        if not isinstance(entry["values"], list) or not all(isinstance(v, str) for v in entry["values"]):
            raise UsageError(f"{where}: \"values\" must be a list of strings")
        if entry["id"] in seen:
            raise UsageError(f"{where}: the ID {entry['id']} is used more than once")
        seen.add(entry["id"])
        record = Record(
            id=str(entry["id"]),
            text=str(entry["text"]),
            kind=entry["kind"],
            values=entry["values"],
            source=str(entry["source"]),
            status=entry["status"],
            reason=str(entry.get("reason", "")).strip(),
            basis=str(entry.get("basis", "")).strip(),
            file=str(path),
            index=index,
        )
        for value in record.values:
            for token in extract_tokens(Text(value, language), identifier_pattern):
                record.keys.add(f"{token.kind}:{token.key}")
            record.keys.add(f"text:{' '.join(normalize(value).split())}")
        record.words = content_words(" ".join([record.text, record.basis, record.reason, *record.values]), language)
        record.language = language
        records.append(record)
    return records


def record_has(record: Record, token: Token) -> bool:
    if f"{token.kind}:{token.key}" in record.keys:
        return True
    if token.kind == "number":
        for key in record.keys:
            if key.startswith("number:"):
                parts = key[7:].split(" ", 1)
                if float(parts[0]) == token.value and (len(parts) == 1 or token.unit in (None, parts[1])):
                    return True
    return f"text:{' '.join(normalize(token.text).split())}" in record.keys


# --------------------------------------------------------------------------------------------
# Check
# --------------------------------------------------------------------------------------------


def check(
    sources: list[tuple[str, str]],
    output: tuple[str, str],
    records: list[Record] | None = None,
    identifier_pattern: str | None = None,
    sentences: bool = True,
    max_growth: float | None = None,
    language: str | None = None,
) -> list[Finding]:
    records = records or []
    findings: list[Finding] = []
    if not same_language(sources, output, language):
        sentences, max_growth = False, None  # The words and the length of two languages are not comparable.
    if max_growth is not None:
        source_words, output_words = length_of(sources, output)
        if source_words and output_words > source_words * (1 + max_growth / 100):
            growth = 100 * (output_words - source_words) / source_words
            findings.append(
                Finding(output[0], 1, "warning", "length",
                        f"The output has {growth:+.0f} % words compared with the sources (maximum +{max_growth:g} %)",
                        f"{source_words} words -> {output_words} words",
                        "Make the text shorter: use a table for parallel facts, delete repeated labels and repeated "
                        "summaries. Reader aids that add facts are permitted.")
            )
    output_name, output_raw = output
    out_text = Text(output_raw, language)
    out_tokens = extract_tokens(out_text, identifier_pattern)
    source_texts = [(name, Text(raw)) for name, raw in sources]
    source_tokens = [(name, token) for name, text in source_texts for token in extract_tokens(text, identifier_pattern)]
    all_source_tokens = [token for _, token in source_tokens]
    source_search = " ".join(text.search for _, text in source_texts)

    added_records = [r for r in records if r.status == "calculated" or r.source.lower() in ("user", "general")]
    omitted_records = [r for r in records if r.status == "omitted"]

    relative = []
    for name, text in source_texts:
        for match in RELATIVE_DATES.finditer(text.raw):
            relative.append(f"\"{match.group(0)}\" ({name}:{line_of(text.raw, match.start())})")

    # Ledger errors.
    for record in records:
        where = record.file or "ledger"
        if record.status == "calculated" and not record.basis:
            findings.append(
                Finding(where, record.index, "error", "ledger", f"Record {record.id} is calculated but has no basis",
                        record.text, "Add the field \"basis\": the facts and the calculation.")
            )
        if record.status == "omitted" and not record.reason:
            findings.append(
                Finding(where, record.index, "error", "ledger", f"Record {record.id} is omitted but has no reason",
                        record.text, "Add the field \"reason\".")
            )
        if record.status == "used":
            for value in record.values:
                value_tokens = [t for t in extract_tokens(Text(value, record.language), identifier_pattern) if not t.hidden]
                present = contains(out_text.search, value) or (
                    bool(value_tokens) and all(token_in(t, out_tokens, out_text.search) for t in value_tokens)
                )
                if not present:
                    findings.append(
                        Finding(where, record.index, "warning", "ledger", f"Record {record.id} is used, but its value is not in the output",
                                value, "Add the value to the document, or change the status to \"omitted\" with a reason.")
                    )

    # Possible invented facts.
    reported: set[str] = set()
    for token in out_tokens:
        identity = f"{token.kind}:{token.key}"
        if token.hidden or identity in reported:
            continue
        if token_in(token, all_source_tokens, source_search):
            continue
        if any(record_has(record, token) for record in added_records):
            continue
        reported.add(identity)
        suggestion = "If you calculated the value, add a \"calculated\" record with the basis. Else, remove the value or give its source."
        if token.kind == "date" and relative:
            suggestion = f"The source has a relative date: {', '.join(relative[:3])}. Make sure that the date is correct. " + suggestion
        findings.append(
            Finding(output_name, token.line, "warning", "invented", f"{token.kind.capitalize()} is not in the sources",
                    token.text, suggestion)
        )

    # Possible lost facts.
    reported = set()
    for name, token in source_tokens:
        identity = f"{token.kind}:{token.key}"
        if token.hidden or identity in reported:
            continue
        if token_in(token, out_tokens, out_text.search):
            continue
        if any(record_has(record, token) for record in omitted_records):
            continue
        reported.add(identity)
        findings.append(
            Finding(name, token.line, "warning", "lost", f"{token.kind.capitalize()} of the source is not in the output",
                    token.text, "Use the fact, or add an \"omitted\" record with the reason.")
        )

    if sentences:
        out_sentences = split_sentences(out_text)
        source_sentences = [(name, s) for name, text in source_texts for s in split_sentences(text)]
        source_pool = set().union(*(s.words for _, s in source_sentences)) if source_sentences else set()
        source_pool |= content_words(" ".join(line for _, text in source_texts for _, line in text.code_lines), out_text.language)
        out_pool = set().union(*(s.words for s in out_sentences)) if out_sentences else set()
        out_pool |= content_words(" ".join(line for _, line in out_text.code_lines), out_text.language)
        windows = []
        for _, text in source_texts:
            local = split_sentences(text)
            for index in range(len(local)):
                window: set[str] = set()
                for other in local[max(0, index - WINDOW) : index + WINDOW + 1]:
                    window |= other.words
                windows.append(window)
        for sentence in out_sentences:
            if len(sentence.words) < MIN_CONTENT_WORDS:
                continue
            best = max((support(sentence.words, window) for window in windows), default=0.0)
            threshold = CONDITION_THRESHOLD if CONDITION_RE.match(sentence.text) else SUPPORT_THRESHOLD
            if best >= threshold:
                continue
            if any(support(sentence.words, source_pool | r.words) >= threshold for r in added_records):
                continue
            missing = sorted(sentence.words - source_pool)
            findings.append(
                Finding(output_name, sentence.line, "warning", "unsupported",
                        f"Most content words are not in the sources ({len(missing)} of {len(sentence.words)})",
                        snippet(sentence.text),
                        "Make sure that the statement follows from the sources, or record it as \"general\" or \"calculated\".")
            )
        for name, sentence in source_sentences:
            if len(sentence.words) < MIN_CONTENT_WORDS:
                continue
            if support(sentence.words, out_pool) >= SUPPORT_THRESHOLD:
                continue
            if any(support(sentence.words, out_pool | r.words) >= SUPPORT_THRESHOLD for r in omitted_records):
                continue
            missing = sorted(sentence.words - out_pool)
            findings.append(
                Finding(name, sentence.line, "warning", "lost-statement",
                        f"Most content words are not in the output ({len(missing)} of {len(sentence.words)})",
                        snippet(sentence.text),
                        "Use the fact, or add an \"omitted\" record with the reason.")
            )
    findings.sort(key=lambda f: (f.file, f.line, f.check))
    return findings


def same_language(sources: list[tuple[str, str]], output: tuple[str, str], language: str | None = None) -> bool:
    """False if a source and the output have different languages."""
    target = language or languages.detect_language(output[1])
    return all(languages.detect_language(raw) == target for _, raw in sources)


def length_of(sources: list[tuple[str, str]], output: tuple[str, str]) -> tuple[int, int]:
    """Words of the prose and the tables, without code blocks and front matter."""
    def words(raw: str) -> int:
        return len(re.findall(r"[\w][\w'.-]*", Text(raw).prose))
    return sum(words(raw) for _, raw in sources), words(output[1])


def snippet(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


# --------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------


def read(path: Path) -> str:
    if not path.is_file():
        raise UsageError(f"file not found: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")


def format_text(findings: list[Finding]) -> str:
    lines = []
    for f in findings:
        letter = "E" if f.severity == "error" else "W"
        line = f"{f.file}:{f.line}: {letter} {f.check} {f.message}"
        if f.match:
            line += f" | \"{f.match}\""
        if f.suggestion:
            line += f" -> {f.suggestion}"
        lines.append(line)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare the facts of the sources with the facts of an output document.",
        epilog="Exit codes: 0 = no errors, 1 = errors in the ledger, 2 = incorrect command, file, ledger, or configuration.",
    )
    parser.add_argument("--source", nargs="+", type=Path, required=True, help="source texts: notes, a request, an old document")
    parser.add_argument("--output", type=Path, required=True, help="the document that you wrote")
    parser.add_argument("--ledger", type=Path, help="fact ledger (JSON), see references/fact-ledger.md")
    parser.add_argument("--config", type=Path, help="project configuration (default: nearest .controlled-writing.json)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--tokens-only", action="store_true", help="do not compare sentences")
    parser.add_argument("--language", choices=["auto", *languages.LANGUAGES], default="auto",
                        help="language of the output (default: the configuration, or the words of the text)")
    parser.add_argument("--max-growth", type=float, metavar="PERCENT",
                        help="rewrite: report when the output has more than PERCENT %% more words than the sources")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    try:
        if args.config and not args.config.is_file():
            raise UsageError(f"configuration not found: {args.config}")
        config = load_config(args.config or find_config(args.output.resolve()))
        pattern = config.get("identifier_pattern")
        sources = [(str(path), read(path)) for path in args.source]
        output = (str(args.output), read(args.output))
        records = load_ledger(args.ledger, pattern) if args.ledger else []
        language = config.get("language") if args.language == "auto" else args.language
        if args.language == "auto" and languages.language_marker(output[1]):
            language = None  # The marker of the file decides before the configuration.
        comparable = same_language(sources, output, language)
        findings = check(sources, output, records, pattern, sentences=not args.tokens_only, max_growth=args.max_growth,
                         language=language)
        source_words, output_words = length_of(sources, output)
    except UsageError as exc:
        print(f"check_facts.py: {exc}", file=sys.stderr)
        return 2

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = len(findings) - errors
    growth = round(100 * (output_words - source_words) / source_words, 1) if source_words else None
    if not comparable:
        growth = None
    if args.format == "json":
        counts: dict[str, int] = {}
        for finding in findings:
            counts[finding.check] = counts.get(finding.check, 0) + 1
        print(json.dumps({"errors": errors, "warnings": warnings, "checks": counts,
                          "length": {"source_words": source_words, "output_words": output_words, "growth_percent": growth},
                          "same_language": comparable,
                          "findings": [f.as_dict() for f in findings]}, ensure_ascii=False, indent=2))
    else:
        if findings:
            print(format_text(findings))
        if growth is not None:
            print(f"Length: {source_words} words in the sources, {output_words} words in the output ({growth:+g} %).")
        if not comparable:
            print("The sources and the output have different languages. Compared: values only. "
                  "Not compared: sentences and length.")
        print(f"{errors} error(s), {warnings} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
