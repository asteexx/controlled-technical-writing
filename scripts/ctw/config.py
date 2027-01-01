"""The project configuration .controlled-writing.json. The keys are described in lexicons/README.md."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

from ctw.console import UsageError
from ctw.languages import LANGUAGES

CONFIG_NAME = ".controlled-writing.json"
PROFILES = ("standard", "strict")
MODES = ("standard", "specification")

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

# The permitted values of a key, and their names in the message.
CHOICES = {
    "language": ((None, *LANGUAGES), ", ".join(f'"{code}"' for code in LANGUAGES) + ", or null"),
    "variant": (("en-US", "en-GB"), '"en-US" or "en-GB"'),
    "mode": ((None, *MODES), '"standard" or "specification"'),
    "profile": (PROFILES, '"standard" or "strict"'),
    "bold_in_sentence": (("error", "warning", "off"), '"error", "warning", or "off"'),
    "heading_case": (("sentence", "title", "any"), '"sentence", "title", or "any"'),
}
SEVERITIES = (("error", "warning", "review", "allow"), '"error", "warning", "review", or "allow"')
# The fields of an entry of a word list. "note", "inflect", "action", and "replace" can be null.
TEXT_FIELDS = ("term", "pattern", "display", "note", "inflect", "action")
TEXT_LIST_FIELDS = ("replace", "forms", "exclude_forms", "except")
NULL_FIELDS = ("note", "inflect", "action", "replace")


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
    """The values of the file, and the default value of each other key."""
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read configuration {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise UsageError(f"configuration {path} must be a JSON object")
    unknown = set(data) - set(DEFAULT_CONFIG)
    if unknown:
        raise UsageError(f"configuration {path} has unknown keys: {', '.join(sorted(unknown))}")
    config.update(data)
    for problem in config_problems(config):
        raise UsageError(f"configuration: {problem}")
    return config


def is_text_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def config_problems(config: dict) -> Iterator[str]:
    for key, (values, names) in CHOICES.items():
        if config[key] not in values:
            yield f'"{key}" must be {names}'
    if not is_text_list(config["exclude"]):
        yield '"exclude" must be a list of glob patterns'
    pattern = config["identifier_pattern"]
    if pattern is not None and not isinstance(pattern, str):
        yield '"identifier_pattern" must be a string or null'
    elif pattern:
        try:
            re.compile(pattern)
        except re.error as exc:
            yield f'"identifier_pattern" does not compile: {exc}'
    for key in ("disable", "extra_abbreviations"):
        if not is_text_list(config[key]):
            yield f'"{key}" must be a list of strings'
    if config["permitted_abbreviations"] is not None and not is_text_list(config["permitted_abbreviations"]):
        yield '"permitted_abbreviations" must be a list of strings or null'
    synonyms = config["forbidden_synonyms"]
    if not isinstance(synonyms, dict) or not all(is_text_list(words) for words in synonyms.values()):
        yield '"forbidden_synonyms" must give a list of strings for each term'
    yield from word_list_problems(config["lists"])


def word_list_problems(lists: object) -> Iterator[str]:
    """The keys that the linter reads in each word list. scripts/build_references.py checks the lists of the skill."""
    if not isinstance(lists, list) or not all(isinstance(item, dict) for item in lists):
        yield '"lists" must be a list of word lists'
        return
    for number, item in enumerate(lists, start=1):
        where = f'"lists", list {number}'
        missing = next((key for key in ("rule", "severity", "entries") if key not in item), None)
        if missing:
            yield f'{where}: the key "{missing}" is missing'
        elif not isinstance(item["rule"], str):
            yield f'{where}: "rule" must be a string'
        elif not isinstance(item["entries"], list):
            yield f'{where}: "entries" must be a list'
        else:
            yield from (f"{where}: {problem}" for problem in choice_problems(item))
            for index, entry in enumerate(item["entries"], start=1):
                yield from (f"{where}, entry {index}: {problem}" for problem in entry_problems(entry))


def choice_problems(item: dict) -> Iterator[str]:
    """The keys that a word list and its entries have in common. Each of them has a fixed set of values."""
    for key in ("severity", "strict_severity"):
        if key in item and item[key] not in SEVERITIES[0]:
            yield f'"{key}" must be {SEVERITIES[1]}'
    for key, values in (("modes", MODES), ("profiles", PROFILES)):
        if key in item and not (is_text_list(item[key]) and set(item[key]) <= set(values)):
            yield f'"{key}" must be a list with "{values[0]}" or "{values[1]}"'


def entry_problems(entry: object) -> Iterator[str]:
    if not isinstance(entry, dict) or not ("term" in entry or {"pattern", "display"} <= set(entry)):
        yield 'give "term", or "pattern" and "display"'
        return
    yield from choice_problems(entry)
    given = [key for key in entry if entry[key] is not None or key not in NULL_FIELDS]
    for key in TEXT_FIELDS:
        if key in given and not isinstance(entry[key], str):
            yield f'"{key}" must be a string'
    for key in TEXT_LIST_FIELDS:
        if key in given and not is_text_list(entry[key]):
            yield f'"{key}" must be a list of strings'
