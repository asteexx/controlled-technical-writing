#!/usr/bin/env python3
"""Check English, Spanish, and German documents against the rules of the controlled-technical-writing skill.

Usage:
    python scripts/lint_text.py [PATH ...] [--changed-since REF] [--mode standard|specification]
                                [--profile standard|strict] [--config PATH] [--format text|json|github]
                                [--language auto|en|es|de] [--errors-only] [--mermaid simple|mmdc]
                                [--baseline FILE] [--write-baseline FILE]

PATH is a file or a directory. For a directory, the linter checks all .md, .markdown, .mdx, and .txt
files in it, except files in hidden directories. --changed-since REF checks only the text files that
changed since the merge base of REF and HEAD, with uncommitted and untracked files. Then PATH limits the
files to these paths. The "exclude" key of the configuration removes files from the check.

--write-baseline FILE writes the current findings. --baseline FILE hides these findings in later runs.
A finding matches by file, rule ID, matched text, and the text of its line, not by line number.

Exit codes:
    0  No errors (warnings are possible).
    1  One or more errors.
    2  The command, a file, or the configuration is not correct.

The linter reads Markdown and plain text. It does not check fenced code, inline code,
URLs, HTML comments, front matter, and text between <!-- ctw-ignore-start --> and
<!-- ctw-ignore-end -->. Word lists do not apply to text in double quotation marks or
in bold, because such text is quoted text or a UI label. VOC-12 does not report a pronoun ("he", "her")
that refers to a named person: a name comes before it in the same line, in the 300 characters before it, or
in the heading of the section, and no role ("the user") comes before it. A code fence or a ctw-ignore-start marker
that is not closed is an error (GEN-02), because the linter does not check the text after it. An HTML
comment that is not closed is a warning: a Markdown viewer does not show the text after it. A marker
in inline code is not a marker.

Fenced blocks with the language "mermaid" get a diagram check (AID-08): the diagram type, brackets,
labels that must be in quotation marks, "subgraph" and "end", not more than 15 nodes in a flowchart, not more
than 1.2 links for each node (from 8 links), not more than 4 words in an edge label, and not more than 4 boxes
in a chain of a flowchart LR or RL. A reference such as
"(F189)" in an edge label or a box label gives a warning: the reader does not know what it is.
With --mermaid mmdc, the Mermaid CLI (mmdc) also parses each block.

A file can set its mode with the comment <!-- ctw-mode: specification -->.
The linter finds the language of each file (English, Spanish, or German) from its function words. A file can set it
with the comment <!-- ctw-language: es -->, and a project with the key "language". The word lists are in lexicons/es/
and lexicons/de/, and the word forms are in scripts/languages.py. The rules ESP-01 to ESP-03 are for Spanish only, and
the rules DEU-01 to DEU-03 are for German only.
Project settings: .controlled-writing.json in the directory of the file or in a parent directory.
Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import languages  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
LEXICON_DIR = SKILL_DIR / "lexicons"
CONFIG_NAME = ".controlled-writing.json"
WORD_LIST_FILES = ["words.json", "grammar.json", "slop.json"]
# Maximum words per sentence: (instruction or risk notice, information text or note).
PROFILE_LIMITS = {"standard": (25, 30), "strict": (20, 25)}
# Spanish needs more words for the same content. On six pages of the Kubernetes and MDN documentation, the mean
# sentence has 18.1 words in Spanish and 16.4 in English (factor 1.1). These limits stop the same share of sentences.
PROFILE_LIMITS_ES = {"standard": (28, 33), "strict": (22, 28)}
# German uses the English limits. On 15 pages of the Kubernetes documentation, the mean sentence has 14.9 words in German
# and 15.0 in English, and 9 % and 11 % of the sentences have more than 25 words.
SEVERITY_LETTER = {"error": "E", "warning": "W"}

DEFAULT_CONFIG = {
    "language": None,
    "variant": "en-US",
    "mode": None,
    "profile": "standard",
    "permitted_abbreviations": None,
    "extra_abbreviations": [],
    "identifier_pattern": None,
    "forbidden_synonyms": {},
    "lists": [],
    "disable": [],
    "bold_in_sentence": "warning",
    "heading_case": "sentence",
    "exclude": [],
}

IMPERATIVE_VERBS = set(
    """add adjust allow apply assign attach back build calculate call cancel change check choose clean clear click
    close collect compare compile configure confirm connect contact continue copy correct create cut decrease
    define delete deploy describe detach disable disconnect divide do download drag drop edit enable enter
    examine export extract fill find follow generate get give go grant hold identify ignore import increase
    insert install keep kill launch let list load lock log make measure merge monitor mount move obey open
    paste pause plug point press prevent print pull push put read reboot record refresh register reload
    remove rename repeat replace request reset resize restart restore resume retry return revert review
    revoke rotate run save scroll search select send set share sign specify start stop store submit switch
    tag tap test tighten turn type uninstall unlock unmount update upgrade upload use validate verify view
    wait watch write zip""".split()
)
OBJECT_STARTERS = set(
    """the a an this these that those your all each every it them one both no any its their our my some
    another two three four five x p""".split()
)
CONDITION_STARTERS = re.compile(
    r"^(if|when|after|before|to|in|on|from|for|once|while|unless|during|at|with)\b", re.IGNORECASE
)
UNITS = set(
    """ms s sec min h hr hrs d % kb mb gb tb pb kib mib gib tib b px em rem pt hz khz mhz ghz mm cm m km kg g
    °c °f rpm rps qps kbps mbps gbps""".split()
)
SIGNAL_WORDS = {"WARNING", "CAUTION", "DANGER", "NOTE", "IMPORTANT", "NOTICE", "TIP"} | languages.SIGNAL_WORDS_ES | languages.SIGNAL_WORDS_DE
RISK_RE = re.compile(rf"\**(WARNING|CAUTION|DANGER|{languages.RISK_ES}|{languages.RISK_DE})\b")
NOTE_WORDS = r"(?:NOTE|Note|NOTA|Nota|HINWEIS|Hinweis)\b"
NOTE_RE = re.compile(rf"\**{NOTE_WORDS}\**\s*:?")
# AID-01: a terms section must not come before the answer or the key facts.
TERMS_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:terms|glossary|abbreviations|definitions)\b", re.IGNORECASE)
ANSWER_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:answer|summary|key facts|result|results|findings|conclusion)\b", re.IGNORECASE
)
UI_BEFORE = re.compile(
    r"(?:\b(?:click|double-click|right-click|select|tap|press|choose|open|enter|type|clear|check|uncheck|expand|"
    r"collapse|go\s+to|in|on|from|under|the|and|or|label|labeled|named|called)|>|,)\s*$",
    re.IGNORECASE,
)
UI_AFTER = re.compile(
    r"^\s*(?:button|tab|menu|field|option|page|dialog|box|window|link|icon|panel|pane|list|setting|column|"
    r"section|toggle|switch|check\s+box|key|area|view|screen)\b",
    re.IGNORECASE,
)
SMALL_WORDS = set(
    "a an and as at but by for from if in into nor of on or per the to vs via with without".split()
)
ROMAN = re.compile(r"^[IVXLCDM]+$")

HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])(\s+)(\[[ xX]\]\s+)?")
TABLE_RE = re.compile(r"^\s*\|")
TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
QUOTE_PREFIX_RE = re.compile(r"^(\s*>\s?)+")
FOOTNOTE_DEFINITION = r"^(?:\s*>\s?)*\s{0,3}\[\^([^\]\s]+)\]:.*$"
FENCE_RE = re.compile(r"^(\s*(?:>\s*)*)(`{3,}|~{3,})")
FENCE_INFO_RE = re.compile(r"^(\s*(?:>\s*)*)(`{3,}|~{3,})\s*([\w-]*)")
IGNORE_START_RE = re.compile(r"<!--\s*ctw-ignore-start\s*-->")
IGNORE_END_RE = re.compile(r"<!--\s*ctw-ignore-end\s*-->")

# Mermaid diagrams (AID-08).
MERMAID_TYPES = {
    "flowchart", "graph", "sequenceDiagram", "stateDiagram", "stateDiagram-v2", "classDiagram", "erDiagram",
    "gantt", "timeline", "mindmap", "pie", "journey", "gitGraph", "quadrantChart", "requirementDiagram",
    "C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment", "sankey-beta", "xychart-beta",
    "block-beta", "packet-beta", "architecture-beta", "kanban",
}
FLOW_DIRECTIONS = {"TB", "TD", "BT", "RL", "LR"}
FLOW_KEYWORDS = {"subgraph", "end", "direction", "flowchart", "graph", "classDef", "class", "style", "linkStyle", "click"}
MAX_DIAGRAM_NODES = 15
MAX_EDGE_LABEL_WORDS = 4
MAX_LINKS_PER_NODE = 1.2
MIN_LINKS_FOR_DENSITY = 8  # A small diagram can have more links for each box.
MAX_SEQUENCE_PARTICIPANTS = 6  # Each participant is a column of about 200 px.
MAX_BOXES_IN_ROW = 4  # A chain in a flowchart LR or RL: each box is about 200 px wide, and a page is about 900 px.
CHAIN_SEARCH_LIMIT = 20_000  # Steps of the search for the longest chain in a flowchart with loops
SEQUENCE_DECLARATION_RE = re.compile(r"^\s*(?:create\s+)?(?:participant|actor)\s+(.+?)(?:\s+as\s+.*)?\s*$")
SEQUENCE_MESSAGE_RE = re.compile(r"^\s*([^\s:<>+-][^:<>]*?)\s*(?:<<)?--?(?:>>|>|x|\))\s*[+-]?\s*([^:]+?)\s*:")
LINK_RE = re.compile(r"~{3,}|<?(?:-{2,}|={2,}|-\.+-)(?:>|[ox](?![\w]))?")
# A reference in a diagram label: F189, S01, INC-1042. Two or more digits, so that "S3" or "EC2" is not a reference.
LABEL_REFERENCE_RE = re.compile(r"(?<![\w-])[A-Z]{1,5}-?\d{2,}[A-Za-z]?(?![\w])")
NODE_OPEN_RE = re.compile(r"(?<![\w-])([A-Za-z0-9_]+)(\(\(\(|\(\(|\(\[|\[\[|\[\(|\[/|\[\\|\{\{|\[|\(|\{|>(?![>-]))")
NODE_CLOSE = {
    "(((": (")))",), "((": ("))",), "([": ("])",), "[[": ("]]",), "[(": (")]",), "[/": ("/]", "\\]"),
    "[\\": ("\\]", "/]"), "{{": ("}}",), "[": ("]",), "(": (")",), "{": ("}",), ">": ("]",),
}
# VOC-12: a pronoun is correct for a specific person. A name or a role before the pronoun shows what it refers to.
PERSONAL_PRONOUNS = {"he", "she", "him", "his", "her", "hers", "himself", "herself"}
PERSON_WINDOW = 300  # Characters before the pronoun
NAME_RE = re.compile(r"(?<![\w'-])[A-Z][a-z]+(?:-[A-Z][a-z]+)?(?=(?:'s)?(?![\w'-]))")  # "Leonard", "Leonard's"
ROLE_RE = re.compile(
    r"\b(?:(?:the|a|an|each|every|any|one|this|that|your|our)\s+(?:[a-z-]+\s+)?"
    r"(?:user|operator|developer|engineer|administrator|admin|customer|client|reader|writer|author|owner|person|"
    r"member|employee|manager|reviewer|tester|maintainer|contributor|caller|requester|assignee|analyst|student|"
    r"visitor|buyer|driver|worker|technician|player|candidate|applicant|participant|subscriber|consumer)"
    r"|someone|somebody|anyone|anybody|everyone|everybody|nobody)\b",
    re.IGNORECASE,
)
EDGE_TEXT_RE = re.compile(r"(?:--|==|-\.)(?![->=])\s*[^-=.>|\n]+?\s*(?:-->|---|==>|===|\.->|-\.-|--[ox]|==[ox])")


class UsageError(Exception):
    """A file or the configuration cannot be used."""


@dataclass
class Finding:
    file: str
    line: int
    column: int
    severity: str
    rule: str
    message: str
    match: str = ""
    suggestion: str = ""
    start: int = field(default=-1, repr=False)
    end: int = field(default=-1, repr=False)
    context: str = field(default="", repr=False)  # The text of the line, for the baseline

    def as_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "column": self.column,
            "severity": self.severity,
            "rule": self.rule,
            "message": self.message,
            "match": self.match,
            "suggestion": self.suggestion,
        }


@dataclass
class Matcher:
    rule: str
    severity: str
    regex: re.Pattern
    label: str
    suggestion: str
    exceptions: list[str]
    modes: set[str]


@dataclass
class Block:
    kind: str  # paragraph, item, heading, table
    start: int
    end: int
    line: int
    indent: int = 0
    ordered: bool = False
    level: int = 0
    content_start: int = 0
    group: int = -1
    quoted: bool = False
    number: int = 0


# --------------------------------------------------------------------------------------------
# Configuration and word lists
# --------------------------------------------------------------------------------------------


def find_config(start: Path) -> Path | None:
    directory = start if start.is_dir() else start.parent
    for candidate in [directory, *directory.parents]:
        path = candidate / CONFIG_NAME
        if path.is_file():
            return path
        if (candidate / ".git").exists():
            return None
    return None


def load_config(path: Path | None) -> dict:
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read configuration {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise UsageError(f"configuration {path} must be a JSON object")
    unknown = set(data) - set(DEFAULT_CONFIG)
    if unknown:
        raise UsageError(f"configuration {path} has unknown keys: {', '.join(sorted(unknown))}")
    config.update(data)
    if config["language"] not in (None, *languages.LANGUAGES):
        raise UsageError("configuration: \"language\" must be \"en\", \"es\", \"de\", or null")
    if config["variant"] not in ("en-US", "en-GB"):
        raise UsageError("configuration: \"variant\" must be \"en-US\" or \"en-GB\"")
    if config["mode"] not in (None, "standard", "specification"):
        raise UsageError("configuration: \"mode\" must be \"standard\" or \"specification\"")
    if config["profile"] not in PROFILE_LIMITS:
        raise UsageError("configuration: \"profile\" must be \"standard\" or \"strict\"")
    if config["bold_in_sentence"] not in ("error", "warning", "off"):
        raise UsageError("configuration: \"bold_in_sentence\" must be \"error\", \"warning\", or \"off\"")
    if config["heading_case"] not in ("sentence", "title", "any"):
        raise UsageError("configuration: \"heading_case\" must be \"sentence\", \"title\", or \"any\"")
    if not isinstance(config["exclude"], list) or not all(isinstance(p, str) for p in config["exclude"]):
        raise UsageError("configuration: \"exclude\" must be a list of glob patterns")
    if config["identifier_pattern"]:
        try:
            re.compile(config["identifier_pattern"])
        except re.error as exc:
            raise UsageError(f"configuration: \"identifier_pattern\" does not compile: {exc}") from exc
    return config


def inflect(term: str, kind: str | None) -> set[str]:
    words = term.split(" ")
    head, rest = words[0], words[1:]
    heads = {head}
    if kind == "verb":
        heads |= {head + "s", head + "ed", head + "ing"}
        if head.endswith("e"):
            heads |= {head + "d", head[:-1] + "ing"}
        if re.search(r"(s|x|z|ch|sh)$", head):
            heads.add(head + "es")
        if re.search(r"[^aeiou]y$", head):
            heads |= {head[:-1] + "ies", head[:-1] + "ied"}
        if re.fullmatch(r"[^aeiou]*[aeiou][bdgklmnprt]", head):
            heads |= {head + head[-1] + "ed", head + head[-1] + "ing"}
    elif kind == "noun":
        heads |= {head + "s", head + "es"}
        if re.search(r"[^aeiou]y$", head):
            heads.add(head[:-1] + "ies")
    return {" ".join([h, *rest]) for h in heads}


def term_regex(forms: set[str], case_sensitive: bool, hyphen_or_space: bool = False) -> re.Pattern:
    """With hyphen_or_space, a hyphen in a term also matches a space: "blazing-fast" finds "blazing fast"."""
    alternatives = sorted(forms, key=len, reverse=True)
    body = "|".join(re.escape(form).replace(r"\ ", r"\s+") for form in alternatives)
    if hyphen_or_space:
        body = body.replace(r"\-", r"(?:-|\s+)")
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(rf"(?<![\w-])(?:{body})(?![\w-])", flags)


def suggestion_text(entry: dict) -> str:
    replace = entry.get("replace") or []
    action = entry.get("action", "replace" if replace else "rewrite")
    parts = []
    if replace:
        parts.append(" / ".join(replace))
    elif action == "delete":
        parts.append("delete")
    elif action == "quantify":
        parts.append("give the value")
    else:
        parts.append("rewrite")
    if entry.get("note"):
        parts.append(entry["note"])
    return ". ".join(parts)


def limits(profile: str, language: str) -> tuple[int, int]:
    return (PROFILE_LIMITS_ES if language == "es" else PROFILE_LIMITS)[profile]


def entry_forms(entry: dict, language: str) -> set[str]:
    """All forms of a term: the regular forms of its language, and the irregular forms of the key "forms".
    The key "exclude_forms" removes a form that is also another word: "potencia" is not a form to report of "potenciar"."""
    make = languages.INFLECT.get(language, inflect)
    forms = make(entry["term"], entry.get("inflect")) | set(entry.get("forms", []))
    return forms - set(entry.get("exclude_forms", []))


def compile_list(lst: dict, profile: str = "standard", language: str = "en") -> list[Matcher]:
    matchers = []
    list_severity = lst["severity"]
    if list_severity in ("allow", "review") or profile not in lst.get("profiles", PROFILE_LIMITS):
        return matchers
    case_sensitive = lst.get("case_sensitive", False)
    modes = set(lst.get("modes", ["standard", "specification"]))
    for entry in lst["entries"]:
        if profile not in entry.get("profiles", PROFILE_LIMITS):
            continue
        severity = entry.get("severity", list_severity)
        if profile == "strict" and "strict_severity" in entry:
            severity = entry["strict_severity"]
        if severity in ("allow", "review"):
            continue
        if "pattern" in entry:
            flags = re.MULTILINE | (0 if case_sensitive else re.IGNORECASE)
            regex = re.compile(entry["pattern"], flags)
            label = entry["display"]
        else:
            regex = term_regex(entry_forms(entry, language), case_sensitive, hyphen_or_space=True)
            label = entry["term"]
        matchers.append(
            Matcher(
                rule=lst["rule"],
                severity=severity,
                regex=regex,
                label=label,
                suggestion=suggestion_text(entry),
                exceptions=[phrase.lower() for phrase in entry.get("except", [])],
                modes=modes,
            )
        )
    return matchers


def load_json(name: str) -> dict:
    path = LEXICON_DIR / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read word list {path}: {exc}") from exc


class Lexicon:
    def __init__(self, config: dict, language: str = "en") -> None:
        self.config = config
        self.language = language
        self._others: dict[str, Lexicon] = {}
        self.matchers: list[Matcher] = []
        profile = config.get("profile", "standard")
        folder = "" if language == "en" else f"{language}/"
        for name in WORD_LIST_FILES:
            for lst in load_json(folder + name)["lists"]:
                self.matchers += compile_list(lst, profile, language)
        for lst in config.get("lists", []):
            self.matchers += compile_list(lst, profile, language)
        for term, synonyms in config.get("forbidden_synonyms", {}).items():
            for synonym in synonyms:
                self.matchers.append(
                    Matcher(
                        rule="VOC-03",
                        severity="warning",
                        regex=term_regex({synonym.lower()}, False),
                        label=synonym,
                        suggestion=f"{term}. Use one term for one thing.",
                        exceptions=[],
                        modes={"standard", "specification"},
                    )
                )

        # The variants US and UK are for English only. The spelling words of the other languages are in their words.json.
        spelling = load_json("spelling.json")["lists"][0]["entries"] if language == "en" else []
        flag_uk = config["variant"] == "en-US"
        self.spelling: list[tuple[re.Pattern, str]] = []
        for entry in spelling:
            if "inflect" in entry:
                us_forms = inflect(entry["us"], entry["inflect"])
                uk_forms = inflect(entry["uk"], entry["inflect"])
            else:
                us_forms, uk_forms = set(entry["us_forms"]), set(entry["uk_forms"])
            wrong, right = (uk_forms, entry["us"]) if flag_uk else (us_forms, entry["uk"])
            if wrong:
                self.spelling.append((term_regex(wrong, False), right))

        abbreviations = {lst["id"]: lst["entries"] for lst in load_json("abbreviations.json")["lists"]}
        if folder:
            extra = {lst["id"]: lst["entries"] for lst in load_json(folder + "abbreviations.json")["lists"]}
            for name in ("known_abbreviations", "not_abbreviations"):
                abbreviations[name] = abbreviations[name] + extra[f"{language}_{name}"]
        self.not_abbreviations = {entry["term"] for entry in abbreviations["not_abbreviations"]}
        if config.get("permitted_abbreviations") is not None:
            self.known = set(config["permitted_abbreviations"])
            self.strict_abbreviations = True
        else:
            self.known = {entry["term"] for entry in abbreviations["known_abbreviations"]}
            self.strict_abbreviations = False
        self.known |= set(config.get("extra_abbreviations", []))

    def for_language(self, language: str) -> Lexicon:
        """The word lists of a language. The linter loads them at the first document in this language."""
        if language == self.language:
            return self
        if language not in self._others:
            self._others[language] = Lexicon(self.config, language)
        return self._others[language]


# --------------------------------------------------------------------------------------------
# Text views
# --------------------------------------------------------------------------------------------


def blank(chars: list[str], start: int, end: int) -> None:
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = " "


def tokenize(chars: list[str], start: int, end: int) -> None:
    blank(chars, start, end)
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = "X"
            break


class Document:
    """The original text and three views with the same length.

    base:   code, comments, front matter, HTML, images, and URLs removed. Markup is kept.
    words:  base, also without quoted text, bold text, footnotes, and Markdown markers.
    length: like words, but each removed quotation, bold span, code span, and URL is the one-letter word "X".
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.line_starts = [0] + [match.end() for match in re.finditer("\n", text)]
        base = list(text)
        self.ignored_lines: set[int] = set()
        # Blocks that are opened but not closed: (kind, offset of the opening). Kinds: fence, ignore, comment.
        self.unclosed: list[tuple[str, int]] = []
        # Spans between ctw-ignore-start and ctw-ignore-end (or the end of the text).
        self.ignore_spans: list[tuple[int, int]] = []
        self._mask_front_matter(base)
        self._mask_fences(base)
        base_text = "".join(base)
        self._mask_comments(base, base_text)
        base_text = "".join(base)

        code_spans = [m.span() for m in re.finditer(r"(`+)[^\n]+?\1", base_text)]
        for start, end in code_spans:
            blank(base, start, end)
        base_text = "".join(base)
        url_spans = []
        for regex in (
            re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)"),
            re.compile(r"^\s{0,3}\[(?!\^)[^\]\n]+\]:\s+\S+.*$", re.M),
            re.compile(r"</?[A-Za-z][^>\n]*>"),
            re.compile(r"&(?:[A-Za-z]+|#\d+);"),
        ):
            for match in regex.finditer(base_text):
                blank(base, match.start(), match.end())
            base_text = "".join(base)
        for match in re.finditer(r"\[([^\]\n]*)\]\(([^)\n]*)\)", base_text):
            blank(base, match.start(), match.start() + 1)
            blank(base, match.end(1), match.end())
        base_text = "".join(base)
        for match in re.finditer(r"\[([^\]\n]+)\]\[[^\]\n]*\]", base_text):
            blank(base, match.start(), match.start() + 1)
            blank(base, match.end(1), match.end())
        base_text = "".join(base)
        # URLs with any scheme, for example https://, s3://, or repo:// evidence links.
        for match in re.finditer(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s)>\]]+", base_text):
            url_spans.append(match.span())
            blank(base, match.start(), match.end())
        self.base = "".join(base)

        words = list(self.base)
        length = list(self.base)
        for start, end in code_spans + url_spans:
            tokenize(length, start, end)
        self.quote_spans: list[tuple[int, int]] = []
        for kind, regex in (
            ("bold", re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")),
            ("quote", re.compile(r"\"[^\"\n]{1,300}\"")),
            ("quote", re.compile("“[^”\n]{1,300}”")),
            ("quote", re.compile("„[^“”\n]{1,300}[“”]")),
            # Spanish and Swiss texts write «A», German texts »A«. The first sign of the text shows the form.
            ("quote", re.compile("»[^«\n]{1,300}«" if re.match("[^«»]*»", self.base) else "«[^»\n]{1,300}»")),
        ):
            for match in regex.finditer(self.base):
                if words[match.start()] == " ":
                    continue
                if kind == "quote":
                    self.quote_spans.append(match.span())
                blank(words, match.start(), match.end())
                tokenize(length, match.start(), match.end())
                if kind == "quote" and match.group(0)[-2] in ".!?":
                    length[match.end() - 1] = "."
        self.footnote_definition_lines: set[int] = set()
        for match in re.finditer(FOOTNOTE_DEFINITION, self.base, re.M):
            self.footnote_definition_lines.add(self.line_of(match.start()))
            blank(words, match.start(), match.end())
            blank(length, match.start(), match.end())
        for match in re.finditer(r"\[\^[^\]\s]+\](?!:)", self.base):
            blank(words, match.start(), match.end())
            blank(length, match.start(), match.end())
        self._mask_markers(words, length)
        self.words = "".join(words)
        self.length = "".join(length)

    def _mask_front_matter(self, chars: list[str]) -> None:
        match = re.match(r"---\n.*?\n---[ \t]*(\n|\Z)", self.text, re.S)
        if match:
            blank(chars, 0, match.end())

    def _mask_fences(self, chars: list[str]) -> None:
        lines = self.text.split("\n")
        fence = None
        opened = 0
        for number, line in enumerate(lines):
            start = self.line_starts[number]
            match = FENCE_RE.match(line)
            if fence is None and match:
                fence = match.group(2)[0] * 3
                opened = start + len(match.group(1))
                blank(chars, start, start + len(line))
            elif fence is not None:
                blank(chars, start, start + len(line))
                if match and match.group(2).startswith(fence):
                    fence = None
        if fence is not None:
            self.unclosed.append(("fence", opened))

    def _mask_comments(self, chars: list[str], text: str) -> None:
        """Blank the ignored spans and the HTML comments. A marker inside inline code is not a marker."""
        code = [m.span() for m in re.finditer(r"(`+)[^\n]+?\1", text)]

        def in_code(offset: int) -> bool:
            return any(start <= offset < end for start, end in code)

        position = 0
        while match := IGNORE_START_RE.search(text, position):
            if in_code(match.start()):
                position = match.end()
                continue
            end = IGNORE_END_RE.search(text, match.end())
            while end and in_code(end.start()):
                end = IGNORE_END_RE.search(text, end.end())
            if end is None:
                self.unclosed.append(("ignore", match.start()))
                self.ignore_spans.append((match.start(), len(text)))
                break
            self.ignore_spans.append((match.start(), end.end()))
            position = end.end()
        for start, end in self.ignore_spans:
            blank(chars, start, end)
        text = "".join(chars)
        position = 0
        while (start := text.find("<!--", position)) >= 0:
            if in_code(start):
                position = start + 4
                continue
            end = text.find("-->", start + 4)
            if end < 0:
                # A Markdown viewer hides the rest of the file. The linter checks it.
                self.unclosed.append(("comment", start))
                break
            blank(chars, start, end + 3)
            position = end + 3

    def _mask_markers(self, words: list[str], length: list[str]) -> None:
        for number, start in enumerate(self.line_starts):
            end = self.line_starts[number + 1] - 1 if number + 1 < len(self.line_starts) else len(self.text)
            line = self.base[start:end]
            offset = 0
            quote = QUOTE_PREFIX_RE.match(line)
            if quote:
                offset = quote.end()
            rest = line[offset:]
            if TABLE_SEPARATOR_RE.match(rest) and "-" in rest:
                blank(words, start, end)
                blank(length, start, end)
                continue
            heading = HEADING_RE.match(rest)
            item = LIST_RE.match(rest)
            if heading:
                offset += rest.index(heading.group(1)) + len(heading.group(1))
            elif item:
                offset += item.end()
            blank(words, start, start + offset)
            blank(length, start, start + offset)
            if TABLE_RE.match(rest):
                for index in range(start, end):
                    if self.base[index] == "|":
                        words[index] = " "
                        length[index] = " "

    def in_quote(self, offset: int) -> bool:
        return any(start <= offset < end for start, end in self.quote_spans)

    def line_of(self, offset: int) -> int:
        return bisect.bisect_right(self.line_starts, offset)

    def line_text(self, offset: int) -> str:
        number = self.line_of(offset) - 1
        end = self.line_starts[number + 1] - 1 if number + 1 < len(self.line_starts) else len(self.text)
        return " ".join(self.text[self.line_starts[number] : end].split())

    def column_of(self, offset: int) -> int:
        return offset - self.line_starts[self.line_of(offset) - 1] + 1

    def snippet(self, start: int, end: int, limit: int = 60) -> str:
        text = " ".join(self.text[start:end].split())
        return text if len(text) <= limit else text[: limit - 3] + "..."


# --------------------------------------------------------------------------------------------
# Block structure
# --------------------------------------------------------------------------------------------


def parse_blocks(doc: Document) -> list[Block]:
    blocks: list[Block] = []
    current: Block | None = None
    group = -1
    last_item_group_open = False
    lines = doc.text.split("\n")
    for number, raw in enumerate(lines):
        start = doc.line_starts[number]
        end = start + len(raw)
        base_line = doc.base[start:end]
        line_number = number + 1
        if not base_line.strip() or line_number in doc.footnote_definition_lines:
            current = None
            continue
        quote = QUOTE_PREFIX_RE.match(base_line)
        offset = quote.end() if quote else 0
        rest = base_line[offset:]
        if not rest.strip():
            current = None
            continue
        heading = HEADING_RE.match(rest)
        item = LIST_RE.match(rest)
        if heading:
            current = None
            last_item_group_open = False
            content = start + offset + rest.index(heading.group(1)) + len(heading.group(1))
            blocks.append(
                Block(
                    "heading",
                    start,
                    end,
                    line_number,
                    level=len(heading.group(1)),
                    content_start=content,
                    quoted=bool(quote),
                )
            )
            continue
        if TABLE_RE.match(rest):
            last_item_group_open = False
            if current is not None and current.kind == "table":
                current.end = end
            else:
                current = Block("table", start, end, line_number)
                blocks.append(current)
            continue
        if item:
            if not last_item_group_open:
                group += 1
            last_item_group_open = True
            indent = len(item.group(1).replace("\t", "    "))
            current = Block(
                "item",
                start,
                end,
                line_number,
                indent=indent,
                ordered=item.group(2)[0].isdigit(),
                number=int(re.match(r"\d+", item.group(2)).group()) if item.group(2)[0].isdigit() else 0,
                content_start=start + offset + item.end(),
                group=group,
            )
            blocks.append(current)
            continue
        if current is not None and current.kind in ("paragraph", "item"):
            current.end = end
            continue
        indented = len(rest) - len(rest.lstrip(" "))
        if last_item_group_open and indented >= 2 and blocks and blocks[-1].kind in ("item", "paragraph"):
            current = Block("paragraph", start, end, line_number, indent=indented, content_start=start + offset)
            blocks.append(current)
            continue
        last_item_group_open = False
        current = Block("paragraph", start, end, line_number, content_start=start + offset + indented)
        blocks.append(current)
    return blocks


def sentence_spans(doc: Document, block: Block) -> list[tuple[int, int]]:
    segment = doc.length[block.start : block.end]
    raw = []
    for match in re.finditer(r"(?:[^.!?]|[.!?](?!\s|$))+(?:[.!?]+|$)", segment):
        text = match.group(0)
        if not re.search(r"\w", text):
            continue
        left = len(text) - len(text.lstrip())
        raw.append((block.start + match.start() + left, block.start + match.end()))
    return raw


REFERENCE_TOKEN_RE = re.compile(r"[A-Z]{1,5}-?\d+[A-Za-z]?(?:[–-][A-Z]{0,5}-?\d+[A-Za-z]?)?|to|and|[–-]")


def strip_references(text: str) -> str:
    """Remove each group in parentheses that holds only references, for example "(F044, F091)" or "(S01; C16)".

    References help the reader check a claim. They do not add reading load, so the cell and edge-label limits
    do not count them.
    """

    def replace(match: re.Match[str]) -> str:
        tokens = [token for token in re.split(r"[\s,;]+", match.group(1)) if token]
        if tokens and any(re.search(r"\d", t) for t in tokens) and all(REFERENCE_TOKEN_RE.fullmatch(t) for t in tokens):
            return " "
        return match.group(0)

    return re.sub(r"\(([^()]*)\)", replace, text)


def has_label_reference(text: str, bare: bool = True) -> bool:
    """True if a diagram label holds a reference, for example "mother of (F189)" or "killed F157".

    With bare=False, only references in parentheses count. A box can have an identifier as its name, for example "INC-1042".
    """
    if strip_references(text) != text:
        return True
    return bare and LABEL_REFERENCE_RE.search(text) is not None


def count_links(text: str) -> int:
    """Count the links of one flowchart line. "A & B --> C" has two links. An invisible link "~~~" does not count."""
    matches = list(LINK_RE.finditer(text))
    if not matches:
        return 0
    bounds = [0] + [position for match in matches for position in (match.start(), match.end())] + [len(text)]
    segments = [text[bounds[i] : bounds[i + 1]] for i in range(0, len(bounds), 2)]
    total = 0
    for index, match in enumerate(matches):
        if not match.group(0).startswith("~"):
            total += (segments[index].count("&") + 1) * (segments[index + 1].count("&") + 1)
    return total


def link_pairs(text: str) -> list[tuple[str, str]]:
    """Give the node pairs of the links of one flowchart line without labels: "A & B --> C" gives (A, C) and (B, C)."""
    matches = list(LINK_RE.finditer(text))
    bounds = [0] + [position for match in matches for position in (match.start(), match.end())] + [len(text)]
    segments = [text[bounds[i] : bounds[i + 1]] for i in range(0, len(bounds), 2)]
    ids = [
        [word for word in re.findall(r"(?<![\w-])[A-Za-z0-9_]+(?![\w])", segment) if word not in FLOW_KEYWORDS and word not in FLOW_DIRECTIONS]
        for segment in segments
    ]
    pairs = []
    for index, match in enumerate(matches):
        if not match.group(0).startswith("~"):
            pairs += [(a, b) for a in ids[index] for b in ids[index + 1]]
    return pairs


def longest_chain(pairs: list[tuple[str, str]]) -> int:
    """Give the number of boxes of the longest chain of links without a repeated box."""
    following: dict[str, set[str]] = {}
    for a, b in pairs:
        if a != b:
            following.setdefault(a, set()).add(b)
    best = 1 if pairs else 0
    steps = 0
    for first in following:
        stack = [(first, (first,))]
        while stack and steps < CHAIN_SEARCH_LIMIT:
            node, path = stack.pop()
            steps += 1
            best = max(best, len(path))
            stack += [(nxt, path + (nxt,)) for nxt in following.get(node, ()) if nxt not in path]
    return best


def sequence_participants(lines: list[str]) -> set[str]:
    """The participants of a sequence diagram: the declared ones and the ones that only send or get a message."""
    names: set[str] = set()
    for line in lines:
        declared = SEQUENCE_DECLARATION_RE.match(line)
        if declared:
            names.add(declared.group(1).strip())
            continue
        message = SEQUENCE_MESSAGE_RE.match(line)
        if message:
            names.update(name.strip() for name in message.groups())
    return names


def count_words(text: str) -> int:
    tokens = [token for token in text.split() if re.search(r"\w", token)]
    count = 0
    skip = False
    for index, token in enumerate(tokens):
        if skip:
            skip = False
            continue
        count += 1
        if re.fullmatch(r"[\d.,]+%?", token) and index + 1 < len(tokens):
            if tokens[index + 1].lower().strip(".,;:") in UNITS:
                skip = True
    return count


def split_parentheses(text: str) -> tuple[str, list[str]]:
    outer = []
    inner: list[str] = []
    depth = 0
    current = []
    for char in text:
        if char == "(":
            if depth == 0:
                current = []
                outer.append(" P ")
            else:
                current.append(char)
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
            if depth == 0:
                inner.append("".join(current))
            else:
                current.append(char)
        elif depth > 0:
            current.append(char)
        else:
            outer.append(char)
    if depth > 0:
        outer.append("".join(current))
    return "".join(outer), inner


def first_words(text: str, count: int = 2) -> list[str]:
    return [word.strip(".,:;!?\"'*").lower() for word in text.split()[:count]]


def strip_conditions(sentence: str, starters: re.Pattern = CONDITION_STARTERS) -> tuple[str, bool]:
    """Remove leading condition, location, and purpose phrases that end with a comma."""
    text = sentence.strip()
    stripped = False
    while starters.match(text) and "," in text[:150]:
        text = text[text.index(",") + 1 :].strip()
        stripped = True
    return text, stripped


def spanish_address(sentence: str) -> str | None:
    """The form of the instruction verb at the start of a Spanish sentence: "usted", "tú", "infinitive", or None."""
    text, _ = strip_conditions(sentence, languages.CONDITION_STARTERS_ES)
    words = [word.strip(".,:;!?¿¡\"'*()") for word in text.split()[:2]]
    if words and words[0].lower() == "no":
        words = words[1:]
    return languages.verb_address(words[0]) if words else None


def is_instruction(sentence: str, language: str = "en") -> bool:
    if language == "es":
        # "Abre" is also "it opens", and "Abrir" can be a noun. Only the form for "usted" shows an instruction.
        # The steps of a numbered list are instructions in each form.
        return spanish_address(sentence) == "usted"
    if language == "de":
        # "Datei öffnen" can be a heading, and "Starte" can be the first person. Only the form with "Sie" shows an instruction.
        return languages.german_address(sentence) == "Sie"
    text, _ = strip_conditions(sentence)
    words = text.split()
    if not words:
        return False
    first = words[0].strip(".,:;!?*").lower()
    if first not in IMPERATIVE_VERBS:
        return False
    if len(words) == 1:
        return True
    second = words[1].strip(".,:;!?\"'*")
    if not second:
        return True
    if first == "make" and second.lower() == "sure":
        return True
    return second.lower() in OBJECT_STARTERS or second[0].isupper() or second[0].isdigit() or second == "X"


# --------------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------------


class Linter:
    def __init__(self, lexicon: Lexicon, config: dict, mode: str) -> None:
        self.lexicon = lexicon
        self.config = config
        self.mode = mode
        self.disabled = set(config.get("disable", []))

    def run(self, path: Path | str, text: str) -> list[Finding]:
        doc = Document(text.replace("\r\n", "\n").replace("\r", "\n"))
        mode = self.mode
        marker = re.search(r"<!--\s*ctw-mode:\s*(standard|specification)\s*-->", doc.text)
        if marker and not self.config.get("_mode_from_cli"):
            mode = marker.group(1)
        language = self.config.get("_language_from_cli")
        if not language:
            language = (
                languages.language_marker(doc.text) or self.config.get("language") or languages.detect_language(doc.text)
            )
        self.language = language
        if language == "de":
            doc.length = languages.mask_periods(doc.length)
        self.words_of_language = self.lexicon.for_language(language)
        self.findings: list[Finding] = []
        self.doc = doc
        self._names: set[str] | None = None
        self._headings: list[tuple[int, str]] | None = None
        self.path = str(path)
        blocks = parse_blocks(doc)
        faq_offset = self._faq_offset(blocks)
        self._check_unclosed()
        self._check_word_lists(mode)
        self._check_spelling()
        self._check_abbreviations()
        self._check_identifiers()
        self._check_sentences(blocks)
        self._check_headings(blocks, faq_offset)
        self._check_lists(blocks)
        self._check_footnotes()
        self._check_bold(blocks)
        self._check_tables(blocks)
        self._check_characters(blocks, faq_offset)
        if language == "es":
            self._check_spanish(blocks)
        elif language == "de":
            self._check_german(blocks)
        self._check_mermaid()
        return self._finish()

    # ---- helpers -------------------------------------------------------------------------

    def add(self, severity: str, rule: str, start: int, end: int, message: str, suggestion: str = "") -> None:
        if rule in self.disabled or severity == "off":
            return
        self.findings.append(
            Finding(
                file=self.path,
                line=self.doc.line_of(start),
                column=self.doc.column_of(start),
                severity=severity,
                rule=rule,
                message=message,
                match=self.doc.snippet(start, end),
                suggestion=suggestion,
                start=start,
                end=end,
                context=self.doc.line_text(start),
            )
        )

    def _finish(self) -> list[Finding]:
        word_findings = [f for f in self.findings if f.message.startswith("Word list:")]
        others = [f for f in self.findings if not f.message.startswith("Word list:")]
        kept: list[Finding] = []
        rank = {"error": 2, "warning": 1}
        # A match is dropped only if a kept match contains it fully and has the same or a higher severity.
        for finding in sorted(word_findings, key=lambda f: (-(f.end - f.start), -rank[f.severity])):
            covered = any(
                k.start <= finding.start and finding.end <= k.end and rank[k.severity] >= rank[finding.severity]
                for k in kept
            )
            if not covered:
                kept.append(finding)
        result = kept + others
        result.sort(key=lambda f: (f.line, f.column, f.rule))
        unique = []
        seen = set()
        for finding in result:
            key = (finding.line, finding.column, finding.rule, finding.message)
            if key not in seen:
                seen.add(key)
                unique.append(finding)
        return unique

    def _faq_offset(self, blocks: list[Block]) -> int:
        for block in blocks:
            if block.kind == "heading":
                text = self.doc.text[block.content_start : block.end]
                if re.search(r"\bFAQ\b|frequently asked|preguntas frecuentes|häufig(?:e|\s+gestellte)\s+fragen", text, re.IGNORECASE):
                    return block.start
        return len(self.doc.text) + 1

    # ---- word lists ----------------------------------------------------------------------

    def _check_unclosed(self) -> None:
        """GEN-02: a block that is not closed hides the rest of the file from the linter or from the reader."""
        for kind, offset in self.doc.unclosed:
            line = self.doc.line_of(offset)
            end = offset + len(self.doc.line_text(offset))
            if kind == "fence":
                self.add(
                    "error", "GEN-02", offset, end,
                    f"The code fence on line {line} is not closed. The linter did not check the text after it.",
                    "Close the code fence.",
                )
            elif kind == "ignore":
                self.add(
                    "error", "GEN-02", offset, end,
                    f"The marker ctw-ignore-start on line {line} has no ctw-ignore-end. "
                    "The linter did not check the text after it.",
                    "Add <!-- ctw-ignore-end --> after the example.",
                )
            else:
                self.add(
                    "warning", "GEN-02", offset, end,
                    f"The HTML comment on line {line} is not closed. A Markdown viewer does not show the text after it.",
                    "Add --> at the end of the comment.",
                )

    def _check_word_lists(self, mode: str) -> None:
        text = self.doc.words
        lower = text.lower()
        for matcher in self.words_of_language.matchers:
            if mode not in matcher.modes:
                continue
            for match in matcher.regex.finditer(text):
                start, end = match.span()
                while start < end and (text[start].isspace() or text[start] in ".!?;:"):
                    start += 1
                if start >= end:
                    continue
                if matcher.exceptions:
                    window = lower[max(0, start - 40) : end + 40]
                    if any(phrase in window for phrase in matcher.exceptions):
                        continue
                if matcher.rule == "VOC-12" and lower[start:end] in PERSONAL_PRONOUNS and self._refers_to_named_person(start):
                    continue
                self.add(
                    matcher.severity,
                    matcher.rule,
                    start,
                    end,
                    f"Word list: {matcher.label}",
                    matcher.suggestion,
                )

    def _person_names(self) -> set[str]:
        """VOC-12: words that are names, for example "Leonard". A name has a capital letter at least once
        in the middle of a sentence and never a small letter in the document."""
        if self._names is None:
            text = self.doc.words
            small = set(re.findall(r"(?<![\w'-])[a-z][a-z'-]*", text))
            names = set()
            for match in NAME_RE.finditer(text):
                word = match.group(0)
                if word.lower() in small or word in names:
                    continue
                before = text[: match.start()].rstrip(" \t*_`\"'(")
                if before and before[-1] not in ".!?:;|#>-\n" and not re.search(r"(?:^|\s)\d+[.)]$", before[-6:]):
                    names.add(word)
            self._names = names
        return self._names

    def _refers_to_named_person(self, start: int) -> bool:
        """VOC-12: a pronoun refers to a specific person if no role ("the user", "an engineer") comes before it
        in the same line or in the 300 characters before it, and a name is in that text or in the heading
        of the section."""
        text = self.doc.words
        line_start = text.rfind("\n", 0, start) + 1
        window = text[min(line_start, max(0, start - PERSON_WINDOW)) : start]
        if ROLE_RE.search(window):
            return False
        if self._headings is None:
            # The heading marks are masked in the words, so the headings come from the text.
            self._headings = [(m.start(), m.group(1)) for m in re.finditer(r"^[ \t]{0,3}#{1,6}[ \t]+(.+)$", self.doc.text, re.M)]
        index = bisect.bisect_right(self._headings, (start, "￿")) - 1
        if index >= 0:
            window += "\n" + self._headings[index][1]
        names = self._person_names()
        return any(match.group(0) in names for match in NAME_RE.finditer(window))

    def _check_spelling(self) -> None:
        variant = "US" if self.config["variant"] == "en-US" else "UK"
        for regex, right in self.words_of_language.spelling:
            for match in regex.finditer(self.doc.words):
                self.add("warning", "VOC-09", match.start(), match.end(), f"Spelling is not {variant}", right)

    def _check_abbreviations(self) -> None:
        text = self.doc.words
        defined: dict[str, int] = {}
        for match in re.finditer(r"\(([A-Z][A-Za-z0-9&-]*[A-Z0-9])s?\)", text):
            defined.setdefault(match.group(1), match.start())
        for match in re.finditer(r"(?<![\w-])([A-Z]{2,}[A-Z0-9&]*)s?\s+\((?=[a-z])", text):
            defined.setdefault(match.group(1), match.start())
        for match in re.finditer(r"(?<![\w&-])([A-Z][A-Z0-9&]*[A-Z0-9])\s+(?:means|stands for|is short for)\b", text):
            defined.setdefault(match.group(1), match.start())
        if self.language == "es":
            # "acuerdo de nivel de servicio (SLA, por sus siglas en inglés)", "SLA significa ..."
            for match in re.finditer(
                r"\(([A-ZÁÉÍÓÚÑ][\w&-]*[A-ZÁÉÍÓÚÑ0-9]),|(?<![\w&-])([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9&]*[A-ZÁÉÍÓÚÑ0-9])\s+"
                r"(?:significa|quiere decir|es la sigla de|\((?=[a-záéíóúñ]))", text
            ):
                defined.setdefault(match.group(1) or match.group(2), match.start())
        elif self.language == "de":
            # "Dienstgütevereinbarung (SLA, englisch für ...)", "SLA (Service-Level-Agreement)", "SLA steht für ..."
            for match in re.finditer(
                r"\(([A-ZÄÖÜ][\w&-]*[A-ZÄÖÜ0-9]),|(?<![\w&-])([A-ZÄÖÜ][A-ZÄÖÜ0-9&]*[A-ZÄÖÜ0-9])\s+"
                r"(?:bedeutet|steht für|ist die Abkürzung|\((?=[A-ZÄÖÜ]?[a-zäöüß]))", text
            ):
                defined.setdefault(match.group(1) or match.group(2), match.start())
        # A glossary table: the first cell of a row is the abbreviation, and the next cell starts with a word.
        for match in re.finditer(r"^\s*\|\s*[`*]*([A-Z][A-Za-z0-9&-]*[A-Z0-9])[`*]*\s*\|\s*[A-Za-z]", self.doc.text, re.M):
            defined.setdefault(match.group(1), match.start(1))
        reported: set[str] = set()
        capital = {"es": "A-ZÁÉÍÓÚÑÜ", "de": "A-ZÄÖÜ"}.get(self.language, "A-Z")
        # In German, an abbreviation is often the first part of a compound: "SLO-Wert".
        after = r"(?![\w&]|-(?![A-ZÄÖÜ][a-zäöüß]))" if self.language == "de" else r"(?![\w&-])"
        token_re = re.compile(
            rf"(?<![\w&-])([{capital}](?:[{capital}0-9&]|-(?=[{capital}0-9]))*[{capital}0-9])(?:s|'s)?{after}(?!\.[a-z]{{1,5}}\b)"
        )
        for match in token_re.finditer(text):
            token = match.group(1)
            if token in reported or sum(c.isupper() for c in token) < 2 or any(c.isdigit() for c in token):
                continue
            if token in self.words_of_language.not_abbreviations or ROMAN.match(token):
                continue
            reported.add(token)
            if self.words_of_language.strict_abbreviations:
                if token not in self.words_of_language.known:
                    self.add(
                        "error",
                        "VOC-10",
                        match.start(),
                        match.end(),
                        "Abbreviation is not in the project list of permitted abbreviations",
                        "Write the full term, or add the abbreviation to the project list.",
                    )
                continue
            if token in self.words_of_language.known:
                continue
            definition = defined.get(token)
            if definition is None or definition > match.end():
                self.add(
                    "warning",
                    "VOC-10",
                    match.start(),
                    match.end(),
                    "Abbreviation is not defined at first use, or the word is in uppercase for emphasis",
                    "Write the full term, then the abbreviation in parentheses. For a project term, add it to "
                    "\"extra_abbreviations\" in .controlled-writing.json. Do not use uppercase for emphasis.",
                )

    def _check_identifiers(self) -> None:
        pattern = self.config.get("identifier_pattern")
        if not pattern:
            return
        for match in re.finditer(pattern, self.doc.words):
            line_start = self.doc.line_starts[self.doc.line_of(match.start()) - 1]
            before = self.doc.words[line_start : match.start()]
            if before.count("(") > before.count(")"):
                continue
            self.add(
                "warning",
                "VOC-15",
                match.start(),
                match.end(),
                "Internal identifier in the text",
                "Say in words what it is. Put the identifier in a footnote or in parentheses.",
            )

    # ---- sentences and paragraphs ---------------------------------------------------------

    def _check_sentences(self, blocks: list[Block]) -> None:
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            original = self.doc.text[block.content_start : block.end].strip()
            plain = re.sub(r"^[*_]+|[*_]+$", "", original)
            risk = bool(RISK_RE.match(original))
            note = bool(NOTE_RE.match(original))
            spans = sentence_spans(self.doc, block)
            if block.kind == "paragraph" and len(spans) > 6:
                self.add(
                    "error",
                    "PAR-03",
                    spans[0][0],
                    spans[0][1],
                    f"Paragraph has {len(spans)} sentences (maximum 6)",
                    "Divide the paragraph at a change of subtopic, or make a list.",
                )
            for index, (start, end) in enumerate(spans):
                sentence = self.doc.length[start:end]
                analysis = re.sub(r"^\s*X\s+", "", sentence)
                instruction = (block.kind == "item" and block.ordered) or is_instruction(analysis, self.language)
                if note:
                    instruction = False
                short_limit, long_limit = limits(self.config.get("profile", "standard"), self.language)
                limit = short_limit if (instruction or risk) else long_limit
                kind = "an instruction" if instruction else ("a risk notice" if risk else "information text")
                outer, inner = split_parentheses(sentence)
                count = count_words(outer)
                if count > limit:
                    self.add(
                        "error",
                        "SEN-01",
                        start,
                        end,
                        f"Sentence has {count} words (maximum {limit} in {kind})",
                        "Divide the sentence. One fact or one action per sentence.",
                    )
                for part in inner:
                    if count_words(part) > limit:
                        self.add(
                            "error",
                            "SEN-01",
                            start,
                            end,
                            f"Text in parentheses has {count_words(part)} words (maximum {limit})",
                            "Write the text as a separate sentence.",
                        )
                if instruction:
                    self._check_instruction(analysis, start, end)
                if note and index == 0:
                    body = re.sub(rf"^\W*{NOTE_WORDS}\W*", "", plain)
                    required = {
                        "es": r"\b(debe|deben|tiene que|tienen que)\b", "de": r"\b(muss|müssen|musst|darf nicht|dürfen nicht)\b",
                    }.get(self.language, r"\b(must|do not)\b")
                    if is_instruction(body, self.language) or re.search(required, body):
                        self.add(
                            "warning",
                            "PRO-05",
                            start,
                            end,
                            "A note contains an instruction, a requirement, or a limit",
                            "Move it to a step, or use a risk notice.",
                        )
                if block.kind == "paragraph":
                    self._check_enumeration(sentence, start)

    def _check_instruction(self, sentence: str, start: int, end: int) -> None:
        if self.language == "es":
            self._check_spanish_instruction(sentence, start, end)
            return
        if self.language == "de":
            self._check_german_instruction(sentence, start, end)
            return
        verbs = "|".join(sorted(IMPERATIVE_VERBS))
        body = sentence.strip()
        command, has_condition = strip_conditions(body)
        first_space = command.find(" ")
        rest = command[first_space:] if first_space > 0 else ""
        second = re.search(
            rf"(?:,\s+(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+)?)({verbs})\s+(the|a|an|this|these|it|them|all|X)\b",
            rest,
            re.IGNORECASE,
        )
        if second:
            self.add(
                "warning",
                "SEN-02",
                start,
                end,
                "Instruction with more than one action",
                "Write one step for each action, unless the actions occur at the same time.",
            )
        if not has_condition:
            late = re.search(
                r"(?<!\bonly)\s(if|when|once|unless)\s(?!to\b)"
                r"|\s(before|after)\s+(you|they|we|the\s+\w+\s+(?:is|are|was|were|has|have))\b",
                body,
            )
            if late and late.start() > 0:
                self.add(
                    "warning",
                    "PRO-02",
                    start,
                    end,
                    f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
                    "Put the condition first, then a comma, then the command.",
                )

    def _check_spanish_instruction(self, sentence: str, start: int, end: int) -> None:
        """SEN-02 and PRO-02 for a Spanish instruction."""
        body = sentence.strip()
        command, has_condition = strip_conditions(body, languages.CONDITION_STARTERS_ES)
        address = spanish_address(command)
        rest = command[command.find(" "):] if " " in command else ""
        for match in re.finditer(
            r"(?:,\s+(?:y\s+)?(?:después\s+|luego\s+)?|\s+y\s+(?:después\s+|luego\s+|a\s+continuación,?\s+)?)([^\W\d_]+)"
            r"\s+(?:el|la|los|las|un|una|su|sus|este|esta|estos|estas|todos|todas|X)\b",
            rest,
        ):
            if address and languages.verb_address(match.group(1)) == address:
                self.add(
                    "warning", "SEN-02", start, end, "Instruction with more than one action",
                    "Write one step for each action, unless the actions occur at the same time.",
                )
                break
        late = None if has_condition else languages.LATE_CONDITION_ES.search(body)
        if late and late.start() > 0:
            self.add(
                "warning", "PRO-02", start, end,
                f"Condition after the command (\"{late.group(1) or late.group(2)} ...\")",
                "Put the condition first, then a comma, then the command.",
            )

    def _check_spanish(self, blocks: list[Block]) -> None:
        """ESP-01: one form of address. ESP-02: opening question marks. ESP-03: separators in numbers."""
        found: dict[str, list[tuple[int, int]]] = {}
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            for start, end in sentence_spans(self.doc, block)[:1] if block.ordered else sentence_spans(self.doc, block):
                address = spanish_address(re.sub(r"^\s*X\s+", "", self.doc.length[start:end]))
                if address == "usted" or (address and block.kind == "item" and block.ordered):
                    found.setdefault(address, []).append((start, end))
        if len(found) > 1:
            main = max(found, key=lambda name: len(found[name]))
            for address, spans in found.items():
                if address != main:
                    self.add(
                        "warning", "ESP-01", *spans[0],
                        f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                        "Use one form in the full document. Default: the imperative for \"usted\" (\"Abra\").",
                    )
        text = self.doc.length
        for match in re.finditer(r"(?<=[\w)])\?", text):
            before = max(text.rfind(mark, 0, match.start()) for mark in ".!?\n")
            if "¿" not in text[before + 1 : match.start()]:
                self.add("error", "ESP-02", match.start(), match.end(), "Question without the opening mark \"¿\"", "Add \"¿\".")
        for match in re.finditer(r"(?<![\w.,-])(?<!versión )[1-9]\d{0,2}(?:(?:\.\d{3})+|(?:,\d{3})+)(?![\w]|[.,]\d)", self.doc.words):
            self.add(
                "warning", "ESP-03", match.start(), match.end(), "Point or comma between the thousands",
                "Write a space: \"30 000\". For four digits, write no space: \"1800\". If it is a decimal number, keep it.",
            )

    def _check_german_instruction(self, sentence: str, start: int, end: int) -> None:
        """SEN-02 and PRO-02 for a German instruction."""
        command, has_condition = languages.german_command(sentence)
        address = languages.german_address(command)
        if address is None:
            return  # A statement in a numbered list
        if languages.has_second_action(command, address):
            self.add(
                "warning", "SEN-02", start, end, "Instruction with more than one action",
                "Write one step for each action, unless the actions occur at the same time.",
            )
        late = None if has_condition else languages.LATE_CONDITION_DE.search(sentence)
        if late:
            self.add(
                "warning", "PRO-02", start, end, f"Condition after the command (\"{late.group(1)} ...\")",
                "Put the condition first, then a comma, then the command.",
            )

    def _check_german(self, blocks: list[Block]) -> None:
        """DEU-01: one form of address. DEU-03: separators in numbers. The word lists check DEU-02."""
        found: dict[str, list[tuple[int, int]]] = {}
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            for index, (start, end) in enumerate(sentence_spans(self.doc, block)):
                address = languages.german_address(re.sub(r"^\s*X\s+", "", self.doc.length[start:end]))
                if address == "Sie" or (address and block.ordered and index == 0):
                    found.setdefault(address, []).append((start, end))
                elif languages.DU_PRONOUN_RE.search(self.doc.words[start:end]):
                    found.setdefault("du", []).append((start, end))
        if len(found) > 1:
            main = max(found, key=lambda name: len(found[name]))
            for address, spans in found.items():
                if address != main:
                    self.add(
                        "warning", "DEU-01", *spans[0],
                        f"Instructions with two forms: \"{main}\" ({len(found[main])}) and \"{address}\" ({len(spans)})",
                        "Use one form in the full document. Default: the imperative with \"Sie\" (\"Öffnen Sie\").",
                    )
        text = self.doc.words
        for match in re.finditer(r"(?<![\w.,-])[1-9]\d{0,2}(?:,\d{3})+(?![\w]|[.,]\d)", text):
            self.add(
                "warning", "DEU-03", match.start(), match.end(), "Comma before three digits",
                "In German, the comma is the decimal sign. Write a space for the thousands: \"30 000\". If it is a decimal number, keep it.",
            )
        unit = r"\s?(?:%|(?:Prozent|[KMGT]i?B|[KMG]?Hz|ms|s|min|h|mm|cm|m|km|kg|g|Euro|EUR|Sekunden|Minuten|Stunden|Tage|Mal)\b|°C|€)"
        for match in re.finditer(rf"(?<![\w.,-])\d+\.(?:\d{{1,2}}|\d{{4,}}|(?<=\b0\.)\d{{3}})(?={unit})", text):
            self.add(
                "warning", "DEU-03", match.start(), match.end(), "Point as the decimal sign",
                "Write a comma: \"99,9 %\". For readers in Switzerland, the point is correct.",
            )
        points = list(re.finditer(r"(?<![\w.,-])(?<!Version )[1-9]\d{0,2}(?:\.\d{3})+(?![\w]|\.\d)", text))
        spaces = list(re.finditer("(?<![\\w.,-])[1-9]\\d{0,2}(?:[ \u00a0\u202f]\\d{3})+(?![\\w]|[.]\\d)", text))
        if points and spaces:
            fewer, more = sorted((points, spaces), key=len)
            self.add(
                "warning", "DEU-03", fewer[0].start(), fewer[0].end(),
                f"Two separators of thousands: \"{more[0].group(0)}\" and \"{fewer[0].group(0)}\"",
                "Use one separator in the full document. Default: a space.",
            )

    def _check_enumeration(self, sentence: str, start: int) -> None:
        # The rule starts at three items. The linter reports four or more items to limit noise.
        if self.language == "es":  # No comma before "y": "a, b, c y d"
            item = r"[\w-]+(?:\s+[\w-]+){0,3}"
            match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:y|e|o|u)\s+[\w-]+", sentence)
        elif self.language == "de":  # An item is a noun with an optional article and adjective. A comma also separates clauses.
            item = r"(?:(?:der|die|das|den|dem|eine?[nmr]?|[a-zäöüß]+e[nmrs]?)\s+){0,2}[A-ZÄÖÜ][\w-]+"
            match = re.search(rf"(?:\b{item},\s+){{2,}}{item}\s+(?:und|oder|sowie)\s+{item}", sentence)
        else:
            match = re.search(r"(?:\b[\w-]+(?:\s+[\w-]+){0,3},\s+){3,}(?:and|or)\s+[\w-]+", sentence)
        if match and "X" not in match.group(0).split():
            self.add(
                "warning",
                "LST-01",
                start + match.start(),
                start + match.end(),
                "Series of four or more items in a sentence",
                "Use a vertical list.",
            )

    # ---- headings, lists, footnotes, formatting ---------------------------------------------

    def _check_headings(self, blocks: list[Block], faq_offset: int) -> None:
        headings = [b for b in blocks if b.kind == "heading" and not b.quoted]
        level_one = [h for h in headings if h.level == 1]
        terms_heading = {"es": languages.TERMS_HEADING_ES, "de": languages.TERMS_HEADING_DE}.get(self.language, TERMS_HEADING)
        answer_heading = {"es": languages.ANSWER_HEADING_ES, "de": languages.ANSWER_HEADING_DE}.get(self.language, ANSWER_HEADING)
        for heading in level_one[1:]:
            self.add("warning", "SLP-20", heading.start, heading.end, "More than one level-1 heading", "Use one title.")
        previous = 0
        for heading in headings:
            text = self.doc.text[heading.content_start : heading.end].strip().rstrip("#").strip()
            if previous and heading.level > previous + 1:
                self.add(
                    "warning",
                    "SLP-20",
                    heading.start,
                    heading.end,
                    f"Heading level {heading.level} after level {previous}",
                    "Do not skip heading levels.",
                )
            previous = heading.level
            if (
                heading.level >= 2
                and terms_heading.search(text)
                and any(answer_heading.search(self.doc.text[h.content_start : h.end]) for h in headings if h.start > heading.start)
            ):
                self.add(
                    "warning",
                    "AID-01",
                    heading.start,
                    heading.end,
                    "Terms section before the answer or the key facts",
                    "Put the answer or the key facts first. Move the terms after them, or to the end.",
                )
            if text.endswith(":"):
                self.add("warning", "SLP-20", heading.start, heading.end, "Heading ends with a colon", "Remove the colon.")
            if text.endswith("?") and heading.start < faq_offset:
                self.add(
                    "warning",
                    "SLP-20",
                    heading.start,
                    heading.end,
                    "Question as a heading outside an FAQ",
                    "Use a noun phrase or a verb phrase.",
                )
            if self.config.get("heading_case") == "sentence" and self._is_title_case(text, self.language):
                self.add(
                    "warning",
                    "SLP-19",
                    heading.start,
                    heading.end,
                    "Heading in title case",
                    "Use sentence case, unless the project uses title case.",
                )

    @staticmethod
    def _is_title_case(text: str, language: str = "en") -> bool:
        clean = re.sub(r"`[^`]*`|\[[^\]]*\]\([^)]*\)|\([^)]*\)", " ", text)
        if language == "de":  # All nouns have a capital letter. A capital article or preposition in the heading shows title case.
            return any(
                word[:1].isupper() and not word.isupper() and word.lower() in languages.SMALL_WORDS_DE
                for word in re.findall(r"(?<=[^\W\d_]\s)[^\W\d_]+", clean)
            )
        small_words = languages.SMALL_WORDS_ES if language == "es" else SMALL_WORDS
        words = [w.strip(".,:;!?\"'*") for w in clean.split()]
        words = [w for w in words if w and w[0].isalpha()]
        significant = [w for w in words[1:] if w.lower() not in small_words and not w.isupper()]
        if len(significant) < 2:
            return False
        return all(w[0].isupper() for w in significant)

    def _check_lists(self, blocks: list[Block]) -> None:
        groups: dict[int, list[Block]] = {}
        for block in blocks:
            if block.kind == "item":
                groups.setdefault(block.group, []).append(block)
        for group_id, items in groups.items():
            indents = sorted({item.indent for item in items})
            top = indents[0]
            levels = {indent: level for level, indent in enumerate(indents)}
            if len(indents) > 2:
                deep = next(item for item in items if levels[item.indent] >= 2)
                self.add("warning", "LST-05", deep.start, deep.end, "List with more than one sub-level", "Divide the list or use a table.")
            top_items = [item for item in items if item.indent == top]
            first = items[0]
            # A numbered list that starts after 1 continues a list that a notice or a code block interrupted.
            continuation = first.ordered and first.number > 1
            if len(top_items) == 1 and len(items) == 1 and not continuation:
                self.add("warning", "SLP-20", items[0].start, items[0].end, "List with one item", "Write a sentence.")
            first = items[0]
            index = blocks.index(first)
            previous = blocks[index - 1] if index > 0 else None
            # The linter reports a list with no introduction, or with a broken one. The review checks the colon.
            lead_ok = False
            if previous is not None:
                previous_text = self.doc.text[previous.content_start : previous.end].strip()
                ending = self.doc.text[previous.start : previous.end].rstrip().rstrip("*_`")
                if previous.kind in ("heading", "item"):
                    lead_ok = True
                elif RISK_RE.match(previous_text):
                    lead_ok = True
                elif previous.kind == "paragraph":
                    lead_ok = bool(re.search(r"[.:!?)\"]$", ending))
            if not lead_ok and first.indent == top and not continuation:
                self.add(
                    "warning",
                    "LST-02",
                    first.start,
                    first.end,
                    "List without a lead-in sentence",
                    "Write a complete lead-in sentence that ends with a colon.",
                )
            for item in items:
                content = self.doc.text[item.content_start : item.end]
                # The length view replaces inline code with "X", so an item that ends with code is not reported.
                stripped = self.doc.length[item.content_start : item.end].rstrip()
                bad_end = {"es": r"(,|;|\by|\bo)$", "de": r"(,|;|\bund|\boder)$"}.get(self.language, r"(,|;|\band|\bor)$")
                if re.search(bad_end, stripped):
                    self.add(
                        "warning",
                        "LST-03",
                        item.start,
                        item.end,
                        "List item ends with a comma, a semicolon, or a conjunction" if self.language != "en"
                        else "List item ends with a comma, a semicolon, \"and\", or \"or\"",
                        "Remove it. End an item with a period only if it is a full sentence.",
                    )
                if re.match(r"\*\*[^*\n]+?:\*\*|\*\*[^*\n]+?\*\*\s*:", content.strip()):
                    self.add(
                        "warning",
                        "SLP-20",
                        item.start,
                        item.end,
                        "List item starts with a bold label",
                        "Use a paragraph for reasoning or a table for comparison. Definitions are permitted.",
                    )

    def _check_footnotes(self) -> None:
        text = self.doc.base
        definitions = {m.group(1): m.start() for m in re.finditer(FOOTNOTE_DEFINITION, text, re.M)}
        markers: dict[str, int] = {}
        for match in re.finditer(r"\[\^([^\]\s]+)\](?!:)", text):
            if self.doc.in_quote(match.start()):
                continue
            markers.setdefault(match.group(1), match.start())
        for name, offset in markers.items():
            if name not in definitions:
                self.add("error", "REF-02", offset, offset + len(name) + 3, f"Footnote [^{name}] has no definition", "Add the footnote.")
        for name, offset in definitions.items():
            if name not in markers:
                self.add("error", "REF-02", offset, offset + len(name) + 4, f"Footnote [^{name}] has no marker in the text", "Add the marker or remove the footnote.")

    def _check_bold(self, blocks: list[Block]) -> None:
        severity = self.config.get("bold_in_sentence", "warning")
        if severity == "off":
            return
        for block in blocks:
            if block.kind not in ("paragraph", "item"):
                continue
            segment = self.doc.base[block.content_start : block.end]
            for match in re.finditer(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", segment):
                if not segment[: match.start()].strip(" >"):
                    continue
                if self.doc.in_quote(block.content_start + match.start()):
                    continue
                label = match.group(2).strip().rstrip(":")
                if label.upper() in SIGNAL_WORDS:
                    continue
                before = segment[max(0, match.start() - 30) : match.start()]
                after = segment[match.end() : match.end() + 20]
                if self.language == "es" and languages.UI_BEFORE_ES.search(before):
                    continue
                if self.language == "de" and (languages.UI_BEFORE_DE.search(before) or languages.UI_AFTER_DE.match(after)):
                    continue
                if UI_BEFORE.search(before) or UI_AFTER.match(after):
                    continue
                start = block.content_start + match.start()
                self.add(
                    severity,
                    "SLP-19",
                    start,
                    start + len(match.group(0)),
                    "Bold text inside a sentence",
                    "Use bold only for UI labels and signal words. Not for emphasis.",
                )

    def _check_tables(self, blocks: list[Block]) -> None:
        """TBL-01: long table cells. SLP-19: more than one bold value in a table row."""
        limit = limits(self.config.get("profile", "standard"), self.language)[1]
        for block in blocks:
            if block.kind != "table":
                continue
            first = self.doc.line_of(block.start) - 1
            last = self.doc.line_of(block.end) - 1
            for number in range(first, last + 1):
                start = self.doc.line_starts[number]
                end = self.doc.line_starts[number + 1] - 1 if number + 1 < len(self.doc.line_starts) else len(self.doc.text)
                base_line = self.doc.base[start:end]
                rest = QUOTE_PREFIX_RE.sub("", base_line)
                if TABLE_SEPARATOR_RE.match(rest) and "-" in rest:
                    continue
                pipes = [start + i for i, char in enumerate(base_line) if char == "|" and (i == 0 or base_line[i - 1] != "\\")]
                for left, right in zip(pipes, pipes[1:]):
                    words = count_words(strip_references(self.doc.length[left + 1 : right]))
                    if words > limit:
                        self.add(
                            "warning",
                            "TBL-01",
                            left + 1,
                            right,
                            f"Table cell has {words} words (maximum {limit})",
                            "Keep a short value in the cell. Move a long list or an explanation under the table, "
                            "to a footnote, or to more rows.",
                        )
                bold = list(re.finditer(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1", base_line))
                if len(bold) > 1:
                    self.add(
                        "warning",
                        "SLP-19",
                        start + bold[1].start(),
                        start + bold[1].end(),
                        f"Table row has {len(bold)} bold values",
                        "Bold only the key value of a row in a key-facts table (AID-01).",
                    )

    def _check_characters(self, blocks: list[Block], faq_offset: int) -> None:
        text = self.doc.length
        headings = [(b.start, b.end) for b in blocks if b.kind == "heading"]

        def in_heading(offset: int) -> bool:
            return any(start <= offset < end for start, end in headings)

        for match in re.finditer(r"!", text):
            before = text[match.start() - 1] if match.start() else ""
            if before.isalpha() and ord(before) > 0x024F:
                continue  # Text in another script, for example the page title "С Днем Прогресса!", stays as it is.
            self.add("error", "SLP-11", match.start(), match.end(), "Exclamation mark", "Use a period.")
        for match in re.finditer(r";", text):
            self.add("error", "PUN-01", match.start(), match.end(), "Semicolon", "Write two sentences or a list.")
        for match in re.finditer(r"\?", text):
            if match.start() >= faq_offset or in_heading(match.start()):
                continue
            self.add("warning", "SLP-07", match.start(), match.end(), "Question in the text", "Write the answer as a statement.")
        for match in re.finditer("—|(?<=\\s)--(?=\\s)", text):
            self.add("warning", "SLP-11", match.start(), match.end(), "Em dash", "Use a period, a colon, or parentheses.")
        if self.language == "de":  # "10–20" is a range. A dash with spaces divides a sentence.
            for match in re.finditer(r"(?<=[^\s|])\s–\s(?=[^\s|])", text):
                self.add("warning", "SLP-11", match.start(), match.end(), "Dash in a sentence", "Use a period, a colon, or parentheses.")
        for match in re.finditer("\\.\\.\\.|…", text):
            self.add("warning", "SLP-11", match.start(), match.end(), "Ellipsis", "Delete it. Give the full information.")
        emoji = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
        for match in emoji.finditer(self.doc.base):
            self.add("error", "SLP-19", match.start(), match.end(), "Emoji or decorative symbol", "Delete it.")
        for match in re.finditer("[←-⇿]", self.doc.base):
            self.add("warning", "SLP-19", match.start(), match.end(), "Arrow symbol", "Use words, or \">\" in a menu path.")
        lines_with_curly: set[int] = set()
        for match in re.finditer("[“”‘’]", self.doc.base):
            line = self.doc.line_of(match.start())
            if self.language == "de" and "„" in self.doc.base[self.doc.line_starts[line - 1] : match.start()] and match.group(0) == "“":
                continue  # „A“ is correct in German.
            if line in lines_with_curly:
                continue
            lines_with_curly.add(line)
            self.add("warning", "SLP-19", match.start(), match.end(), "Curly quotation mark or apostrophe",
                     {"es": "Use « » or straight quotation marks.", "de": "Use „ “ or straight quotation marks."}.get(
                         self.language, "Use straight quotation marks."))

    # ---- Mermaid diagrams -------------------------------------------------------------------

    def _mermaid_blocks(self) -> list[tuple[int, list[tuple[int, str]]]]:
        """Each Mermaid block: the offset of the opening fence, and (offset, text) for each line."""
        ignored = self.doc.ignore_spans
        blocks = []
        fence = None
        current: list[tuple[int, str]] = []
        start = 0
        mermaid = False
        for number, line in enumerate(self.doc.text.split("\n")):
            offset = self.doc.line_starts[number]
            match = FENCE_INFO_RE.match(line)
            if fence is None:
                if match:
                    fence = match.group(2)[0] * 3
                    mermaid = match.group(3).lower() == "mermaid"
                    start = offset
                    current = []
                continue
            if match and match.group(2).startswith(fence) and not match.group(3):
                if mermaid and not any(a <= start < b for a, b in ignored):
                    blocks.append((start, current))
                fence = None
                continue
            prefix = QUOTE_PREFIX_RE.match(line)
            cut = prefix.end() if prefix else 0
            current.append((offset + cut, line[cut:]))
        return blocks

    def _check_mermaid(self) -> None:
        for start, lines in self._mermaid_blocks():
            body = [(offset, text) for offset, text in lines if text.strip() and not text.strip().startswith("%%")]
            if body and body[0][1].strip() == "---":  # Front matter with the diagram configuration
                close = next((i for i, (_, text) in enumerate(body[1:], start=1) if text.strip() == "---"), None)
                body = body[close + 1 :] if close is not None else []
            if not body:
                self.add("error", "AID-08", start, start + 3, "Empty Mermaid block", "Add the diagram or remove the block.")
                continue
            offset, first = body[0]
            words = first.split()
            kind = words[0] if words else ""
            if kind not in MERMAID_TYPES:
                self.add(
                    "error",
                    "AID-08",
                    offset,
                    offset + len(first),
                    f"Unknown Mermaid diagram type \"{kind}\"",
                    "Start with a diagram type, for example \"flowchart LR\" or \"sequenceDiagram\".",
                )
                continue
            errors_before = sum(1 for f in self.findings if f.severity == "error")
            if kind in ("flowchart", "graph"):
                if len(words) > 1 and words[1] not in FLOW_DIRECTIONS:
                    self.add("error", "AID-08", offset, offset + len(first), f"Unknown flowchart direction \"{words[1]}\"", "Use TB, TD, BT, RL, or LR.")
                self._check_flowchart(start, body[1:], words[1] if len(words) > 1 else "TD")
            elif kind == "sequenceDiagram":
                participants = sequence_participants([line for _, line in body[1:]])
                if len(participants) > MAX_SEQUENCE_PARTICIPANTS:
                    self.add(
                        "warning",
                        "AID-08",
                        start,
                        start + 3,
                        f"Sequence diagram has {len(participants)} participants (maximum {MAX_SEQUENCE_PARTICIPANTS})",
                        "Each participant is a column, and the diagram gets wide. Divide the events into two diagrams.",
                    )
            elif kind in ("classDiagram", "stateDiagram", "stateDiagram-v2"):
                text = "\n".join(re.sub(r"\"[^\"\n]*\"", "", line) for _, line in body)
                if text.count("{") != text.count("}"):
                    self.add("error", "AID-08", offset, offset + len(first), "Braces { } are not balanced in the diagram", "Close each block with \"}\".")
            errors_now = sum(1 for f in self.findings if f.severity == "error")
            if self.config.get("_mermaid") == "mmdc" and errors_now == errors_before:
                self._check_mermaid_cli(start, [text for _, text in lines])

    def _check_flowchart(self, start: int, lines: list[tuple[int, str]], direction: str = "TD") -> None:
        nodes: set[str] = set()
        links = 0
        pairs: list[tuple[str, str]] = []
        referenced: list[str] = []  # Labels with a reference, for example "mother of (F189)"
        open_subgraphs: list[int] = []
        for offset, raw in lines:
            line = raw.rstrip()
            stripped = line.strip()
            first = stripped.split()[0] if stripped else ""
            if first == "end" and stripped == "end":
                if open_subgraphs:
                    open_subgraphs.pop()
                else:
                    self.add("error", "AID-08", offset, offset + len(line), "\"end\" without \"subgraph\"", "Remove the line or add the subgraph.")
                continue
            if first == "subgraph":
                open_subgraphs.append(offset)
            if first in ("classDef", "class", "style", "linkStyle", "click", "direction"):
                continue
            referenced.extend(self._check_edge_labels(offset, line))
            # Edge labels between pipes are not node labels.
            line = re.sub(r"\|[^|\n]*\|", lambda m: " " * len(m.group(0)), line)
            problem, spans, ids = self._flowchart_labels(line)
            if problem:
                severity, message, suggestion = problem
                self.add(severity, "AID-08", offset, offset + len(raw.rstrip()), message, suggestion)
                if severity == "error":
                    continue
            referenced.extend(line[a:b].strip() for a, b in spans if has_label_reference(line[a:b], bare=False))
            if first == "subgraph":
                continue
            rest = list(line)
            for a, b in spans:
                for index in range(a, b):
                    rest[index] = " "
            remainder = re.sub(r":::[\w-]+", " ", "".join(rest))
            remainder = EDGE_TEXT_RE.sub(" --> ", remainder)
            remainder = re.sub(r"\"[^\"]*\"", " ", remainder)
            links += count_links(remainder)
            pairs += link_pairs(remainder)
            for word in re.findall(r"(?<![\w-])[A-Za-z0-9_]+(?![\w])", remainder):
                if word not in FLOW_KEYWORDS and word not in FLOW_DIRECTIONS:
                    nodes.add(word)
            nodes.update(ids)
        for offset in open_subgraphs:
            self.add("error", "AID-08", offset, offset + 8, "\"subgraph\" without \"end\"", "Add a line \"end\" after the nodes of the subgraph.")
        if len(nodes) > MAX_DIAGRAM_NODES:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart has {len(nodes)} nodes (maximum {MAX_DIAGRAM_NODES})",
                "Divide the diagram by the question that it answers. Do not delete or merge items only to meet the limit.",
            )
        chain = longest_chain(pairs) if direction in ("LR", "RL") else 0
        if chain > MAX_BOXES_IN_ROW:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart {direction} has a chain of {chain} boxes in one row (maximum {MAX_BOXES_IN_ROW})",
                "Each box is about 200 px wide. The diagram is wider than the page, and the reader sees small text. "
                "Draw the chain top-down (flowchart TD). For events in time, use a timeline.",
            )
        if referenced:
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Diagram has {len(referenced)} labels with a reference, for example \"{referenced[0]}\"",
                "The reader does not know what the reference is. Remove the references from the diagram. "
                "Give them in the text before the diagram or in a line \"Facts:\" under the diagram.",
            )
        if nodes and links >= MIN_LINKS_FOR_DENSITY and links > MAX_LINKS_PER_NODE * len(nodes):
            self.add(
                "warning",
                "AID-08",
                start,
                start + 3,
                f"Flowchart has {links} links for {len(nodes)} nodes (maximum {MAX_LINKS_PER_NODE} for each node)",
                "The lines will cross. For relations, use one star diagram for each main person and a table for the other relations. "
                "For a process, divide it into stages.",
            )

    def _check_edge_labels(self, offset: int, line: str) -> list[str]:
        """AID-08: long edge labels make a diagram wide. Return the labels that have a reference such as "F189"."""
        labels = [match.group(1) for match in re.finditer(r"\|([^|\n]*)\|", line)]
        for match in EDGE_TEXT_RE.finditer(re.sub(r"\|[^|\n]*\|", " ", line)):
            labels.append(re.sub(r"^(?:--|==|-\.)\s*|\s*(?:-->|---|==>|===|\.->|-\.-|--[ox]|==[ox])$", "", match.group(0)))
        referenced = []
        for label in labels:
            text = label.strip().strip('"')
            if has_label_reference(text):
                referenced.append(text)
            words = count_words(strip_references(text))
            if words > MAX_EDGE_LABEL_WORDS:
                self.add(
                    "warning",
                    "AID-08",
                    offset,
                    offset + len(line),
                    f"Edge label has {words} words (maximum {MAX_EDGE_LABEL_WORDS})",
                    "Shorten the label. Put the details in the text or in a table under the diagram.",
                )
        return referenced

    @staticmethod
    def _flowchart_labels(line: str) -> tuple[tuple[str, str, str] | None, list[tuple[int, int]], set[str]]:
        """Parse the node labels of one flowchart line. Return the first problem, the label spans, and the node IDs."""
        spans: list[tuple[int, int]] = []
        ids: set[str] = set()
        warning = None
        position = 0
        while True:
            match = NODE_OPEN_RE.search(line, position)
            if not match:
                break
            opener = match.group(2)
            closers = NODE_CLOSE[opener]
            inner = match.end()
            ids.add(match.group(1))
            if inner < len(line) and line[inner] == '"':
                end_quote = line.find('"', inner + 1)
                if end_quote < 0:
                    return ("error", "Quotation mark in a label is not closed", "Close the label with a quotation mark."), spans, ids
                after = line[end_quote + 1 :].lstrip(" ")
                closer = next((c for c in closers if after.startswith(c)), None)
                if closer is None:
                    return (
                        ("error", "Text after the quoted label, or the bracket of the node is not closed",
                         f"Write the full label in quotation marks, then \"{closers[0]}\"."),
                        spans,
                        ids,
                    )
                end = line.index(closer, end_quote + 1) + len(closer)
                spans.append((match.start(2), end))
                position = end
                continue
            found = [(line.find(c, inner), c) for c in closers if line.find(c, inner) >= 0]
            if not found:
                return ("error", f"Bracket \"{opener}\" of the node is not closed", f"Close the label with \"{closers[0]}\"."), spans, ids
            close_at, closer = min(found)
            content = line[inner:close_at]
            if re.search(r"[()\"\[\]{}]", content):
                return (
                    ("error", "Label with brackets or quotation marks is not in quotation marks",
                     "Put the label in quotation marks: A[\"Start (step 1)\"]. Use #quot; for a quotation mark."),
                    spans,
                    ids,
                )
            if ":" in content and warning is None:
                warning = ("warning", "Label with a colon is not in quotation marks", "Put the label in quotation marks: A[\"Note: text\"].")
            spans.append((match.start(2), close_at + len(closer)))
            position = close_at + len(closer)
        stack = []
        pairs = {")": "(", "]": "[", "}": "{"}
        rest = list(line)
        for a, b in spans:
            for index in range(a, b):
                rest[index] = " "
        for char in re.sub(r"\"[^\"]*\"", "", "".join(rest)):
            if char in "([{":
                stack.append(char)
            elif char in ")]}":
                if not stack or stack.pop() != pairs[char]:
                    return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
        if stack:
            return ("error", "Brackets are not balanced in the line", "Close each bracket, or put the label in quotation marks."), spans, ids
        return warning, spans, ids

    def _check_mermaid_cli(self, start: int, lines: list[str]) -> None:
        executable = shutil.which("mmdc")
        if executable is None:
            raise UsageError("--mermaid mmdc: the Mermaid CLI (mmdc) is not on the PATH")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "diagram.mmd"
            source.write_text("\n".join(lines) + "\n", encoding="utf-8")
            try:
                result = subprocess.run(
                    [executable, "-i", str(source), "-o", str(Path(directory) / "diagram.svg"), "-q"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise UsageError(f"--mermaid mmdc: the Mermaid CLI did not run: {exc}") from exc
        if result.returncode != 0:
            detail = next((line.strip() for line in (result.stderr or result.stdout).splitlines() if line.strip()), "parse error")
            self.add("error", "AID-08", start, start + 3, f"Mermaid CLI cannot parse the diagram: {detail[:120]}", "Correct the diagram syntax.")


# --------------------------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------------------------


TEXT_SUFFIXES = {".md", ".markdown", ".mdx", ".txt"}
SKIP_DIRECTORIES = {"node_modules", "__pycache__", "venv"}
BASELINE_VERSION = 1


def format_text(findings: list[Finding]) -> str:
    lines = []
    for f in findings:
        line = f"{f.file}:{f.line}:{f.column}: {SEVERITY_LETTER[f.severity]} {f.rule} {f.message}"
        if f.match:
            line += f" | \"{f.match}\""
        if f.suggestion:
            line += f" -> {f.suggestion}"
        lines.append(line)
    return "\n".join(lines)


def github_escape(text: str, property_value: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        text = text.replace(":", "%3A").replace(",", "%2C")
    return text


def format_github(findings: list[Finding]) -> str:
    """Workflow commands of GitHub Actions. GitHub shows each finding on its line in the pull request."""
    lines = []
    for f in findings:
        message = f.message
        if f.match:
            message += f" | \"{f.match}\""
        if f.suggestion:
            message += f" -> {f.suggestion}"
        properties = ",".join(
            [
                f"file={github_escape(f.file, True)}",
                f"line={f.line}",
                f"col={f.column}",
                f"title={github_escape(f.rule, True)}",
            ]
        )
        lines.append(f"::{f.severity} {properties}::{github_escape(message)}")
    return "\n".join(lines)


# ---- file selection -----------------------------------------------------------------------


def glob_regex(pattern: str) -> re.Pattern:
    """Translate a glob pattern of the "exclude" key. A pattern without "/" matches a name at any depth."""
    anchored = "/" in pattern.rstrip("/")
    if pattern.endswith("/"):
        pattern += "**"
    pattern = pattern.lstrip("/")
    out = ""
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out += "(?:.*/)?"
            index += 3
        elif pattern.startswith("**", index):
            out += ".*"
            index += 2
        elif pattern[index] == "*":
            out += "[^/]*"
            index += 1
        elif pattern[index] == "?":
            out += "[^/]"
            index += 1
        else:
            out += re.escape(pattern[index])
            index += 1
    if not anchored:
        out = "(?:.*/)?" + out
    return re.compile(out + r"\Z")


def exclude_rules(config: dict) -> list[tuple[bool, re.Pattern]]:
    rules = []
    for pattern in config.get("exclude", []):
        negate = pattern.startswith("!")
        body = pattern[1:] if negate else pattern
        if body:
            rules.append((negate, glob_regex(body)))
    return rules


def is_excluded(relative: str, rules: list[tuple[bool, re.Pattern]]) -> bool:
    """The last rule that matches the file or one of its directories decides. A "!" rule includes the file again."""
    parts = relative.split("/")
    candidates = ["/".join(parts[: index + 1]) for index in range(len(parts))]
    excluded = False
    for negate, regex in rules:
        if any(regex.match(candidate) for candidate in candidates):
            excluded = not negate
    return excluded


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def git(*args: str, cwd: Path | None = None) -> str:
    try:
        result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    except OSError as exc:
        raise UsageError(f"--changed-since needs git: {exc}") from exc
    if result.returncode != 0:
        raise UsageError(f"git {' '.join(args)}: {result.stderr.strip() or 'failed'}")
    return result.stdout


def changed_files(reference: str) -> list[Path]:
    """Text files that changed since the merge base of REF and HEAD, with uncommitted and untracked files."""
    root = Path(git("rev-parse", "--show-toplevel").strip())
    base = git("merge-base", reference, "HEAD", cwd=root).strip()
    names = git("diff", "--name-only", "-z", "--diff-filter=ACMR", base, cwd=root).split("\0")
    names += git("ls-files", "--others", "--exclude-standard", "-z", cwd=root).split("\0")
    files = []
    for name in sorted({n for n in names if n}):
        path = root / name
        if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
            files.append(path)
    return files


def expand(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            for candidate in sorted(path.rglob("*")):
                relative = candidate.relative_to(path).parts
                if any(part.startswith(".") or part in SKIP_DIRECTORIES for part in relative[:-1]):
                    continue
                if candidate.is_file() and candidate.suffix.lower() in TEXT_SUFFIXES:
                    files.append(candidate)
        elif path.is_file():
            files.append(path)
        else:
            raise UsageError(f"file not found: {path}")
    return files


def inside(path: Path, limits: list[Path]) -> bool:
    resolved = path.resolve()
    for limit in limits:
        limit = limit.resolve()
        if resolved == limit or limit in resolved.parents:
            return True
    return False


# ---- baseline -----------------------------------------------------------------------------


def baseline_key(finding: Finding) -> tuple[str, str, str, str]:
    return (finding.file, finding.rule, finding.match, finding.context)


def read_baseline(path: Path) -> dict[tuple[str, str, str, str], int]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read baseline {path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        raise UsageError(f"baseline {path} must be a JSON object with a list \"findings\"")
    counts: dict[tuple[str, str, str, str], int] = {}
    for entry in data["findings"]:
        if not isinstance(entry, dict) or not {"file", "rule", "match"} <= set(entry):
            raise UsageError(f"baseline {path}: each finding needs \"file\", \"rule\", and \"match\"")
        key = (str(entry["file"]), str(entry["rule"]), str(entry["match"]), str(entry.get("context", "")))
        counts[key] = counts.get(key, 0) + 1
    return counts


def apply_baseline(findings: list[Finding], counts: dict[tuple[str, str, str, str], int]) -> tuple[list[Finding], int]:
    """Hide the findings of the baseline.

    A finding matches by file, rule ID, matched text, and the text of its line. The line number is not part of
    the match, so a finding stays hidden when lines move. If the same finding occurs more often than in the
    baseline, the linter shows the additional findings.
    """
    remaining = dict(counts)
    kept = []
    hidden = 0
    for finding in findings:
        key = baseline_key(finding)
        if remaining.get(key, 0) > 0:
            remaining[key] -= 1
            hidden += 1
        else:
            kept.append(finding)
    return kept, hidden


def write_baseline(path: Path, findings: list[Finding]) -> None:
    data = {
        "schema_version": BASELINE_VERSION,
        "findings": [
            {"file": f.file, "rule": f.rule, "match": f.match, "context": f.context, "severity": f.severity}
            for f in sorted(findings, key=lambda f: (f.file, f.line, f.column, f.rule))
        ],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check English, Spanish, and German documents against the controlled-technical-writing rules.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 = no errors, 1 = errors, 2 = incorrect command, file, or configuration.",
    )
    parser.add_argument("files", nargs="*", type=Path, help="Markdown or text files, or directories")
    parser.add_argument("--mode", choices=["standard", "specification"], help="default: standard")
    parser.add_argument(
        "--profile",
        choices=sorted(PROFILE_LIMITS),
        help="standard (default): 25/30 words, relaxed grammar rules; strict: 20/25 words, all rules. "
        "For Spanish: 28/33 and 22/28 words. German has the English limits",
    )
    parser.add_argument(
        "--language", choices=["auto", *languages.LANGUAGES], default="auto",
        help="auto (default): the marker of the file, the configuration, or the words of the file",
    )
    parser.add_argument("--config", type=Path, help=f"project configuration (default: nearest {CONFIG_NAME})")
    parser.add_argument(
        "--format", choices=["text", "json", "github"], default="text", help="github: annotations for GitHub Actions"
    )
    parser.add_argument("--errors-only", action="store_true", help="do not show warnings")
    parser.add_argument(
        "--mermaid",
        choices=["simple", "mmdc"],
        default="simple",
        help="simple (default): built-in check of Mermaid blocks; mmdc: also parse each block with the Mermaid CLI",
    )
    parser.add_argument(
        "--changed-since", metavar="REF", help="check only the text files that changed since the git reference REF"
    )
    parser.add_argument("--baseline", type=Path, metavar="FILE", help="hide the findings that are in this baseline file")
    parser.add_argument("--write-baseline", type=Path, metavar="FILE", help="write the current findings to this file")
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    all_findings: list[Finding] = []
    configs: dict[Path | None, tuple[dict, Lexicon]] = {}
    checked = 0
    excluded = 0
    found_languages: dict[str, str] = {}
    try:
        if not args.files and not args.changed_since:
            raise UsageError("give a file, a directory, or --changed-since REF")
        if args.config and not args.config.is_file():
            raise UsageError(f"configuration not found: {args.config}")
        if args.changed_since:
            for limit in args.files:
                if not limit.exists():
                    raise UsageError(f"file not found: {limit}")
            files = changed_files(args.changed_since)
            if args.files:
                files = [path for path in files if inside(path, args.files)]
        else:
            files = expand(args.files)
        counts = read_baseline(args.baseline) if args.baseline else {}
        for path in files:
            config_path = args.config if args.config else find_config(path.resolve())
            if config_path not in configs:
                config = load_config(config_path)
                if args.profile:
                    config["profile"] = args.profile
                configs[config_path] = (config, Lexicon(config))
            config, lexicon = configs[config_path]
            rules = exclude_rules(config)
            if rules and config_path is not None:
                try:
                    relative = path.resolve().relative_to(config_path.resolve().parent).as_posix()
                except ValueError:
                    relative = None
                if relative is not None and is_excluded(relative, rules):
                    excluded += 1
                    continue
            run_config = dict(config)
            run_config["_mode_from_cli"] = args.mode is not None
            run_config["_mermaid"] = args.mermaid
            run_config["_language_from_cli"] = None if args.language == "auto" else args.language
            mode = args.mode or config.get("mode") or "standard"
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = path.read_text(encoding="utf-8", errors="replace")
            linter = Linter(lexicon, run_config, mode)
            all_findings += linter.run(display_path(path), text)
            found_languages[display_path(path)] = linter.language
            checked += 1
    except UsageError as exc:
        print(f"lint_text.py: {exc}", file=sys.stderr)
        return 2
    except re.error as exc:
        print(f"lint_text.py: a word-list pattern does not compile: {exc}", file=sys.stderr)
        return 2

    if args.write_baseline:
        try:
            write_baseline(args.write_baseline, all_findings)
        except OSError as exc:
            print(f"lint_text.py: cannot write baseline {args.write_baseline}: {exc}", file=sys.stderr)
            return 2
        print(f"Wrote {len(all_findings)} finding(s) of {checked} file(s) to {args.write_baseline}.")
        return 0

    hidden = 0
    if args.baseline:
        all_findings, hidden = apply_baseline(all_findings, counts)
    if args.errors_only:
        all_findings = [f for f in all_findings if f.severity == "error"]
    errors = sum(1 for f in all_findings if f.severity == "error")
    warnings = sum(1 for f in all_findings if f.severity == "warning")
    notes = []
    for code in languages.LANGUAGES[1:]:
        count = sum(language == code for language in found_languages.values())
        if count:
            notes.append(f"{count} in {languages.LANGUAGE_NAMES[code]}")
    if hidden:
        notes.append(f"{hidden} hidden by the baseline")
    if excluded:
        notes.append(f"{excluded} file(s) excluded")
    summary = f"{errors} error(s), {warnings} warning(s) in {checked} file(s)."
    if notes:
        summary = summary[:-1] + f" ({', '.join(notes)})."
    if args.format == "json":
        print(
            json.dumps(
                {
                    "errors": errors,
                    "warnings": warnings,
                    "files": checked,
                    "excluded_files": excluded,
                    "languages": found_languages,
                    "hidden_by_baseline": hidden,
                    "findings": [f.as_dict() for f in all_findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        output = format_github(all_findings) if args.format == "github" else format_text(all_findings)
        if output:
            print(output)
        print(summary)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
