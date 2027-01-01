"""The word lists of lexicons/ and of the project, as patterns that the linter searches."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import languages
from ctw.config import PROFILE_LIMITS
from ctw.console import UsageError

SKILL_DIR = Path(__file__).resolve().parents[3]
LEXICON_DIR = SKILL_DIR / "lexicons"
WORD_LIST_FILES = ["words.json", "grammar.json", "slop.json"]


@dataclass
class Matcher:
    rule: str
    severity: str
    regex: re.Pattern
    label: str
    suggestion: str
    exceptions: list[str]
    modes: set[str]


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
