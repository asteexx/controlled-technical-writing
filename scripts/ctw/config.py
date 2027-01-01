"""The project configuration .controlled-writing.json. The keys are described in lexicons/README.md."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import languages
from ctw.console import UsageError

CONFIG_NAME = ".controlled-writing.json"
# Maximum words per sentence: (instruction or risk notice, information text or note).
PROFILE_LIMITS = {"standard": (25, 30), "strict": (20, 25)}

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
    "language": ((None, *languages.LANGUAGES), ", ".join(f'"{code}"' for code in languages.LANGUAGES) + ", or null"),
    "variant": (("en-US", "en-GB"), '"en-US" or "en-GB"'),
    "mode": ((None, "standard", "specification"), '"standard" or "specification"'),
    "profile": (tuple(PROFILE_LIMITS), '"standard" or "strict"'),
    "bold_in_sentence": (("error", "warning", "off"), '"error", "warning", or "off"'),
    "heading_case": (("sentence", "title", "any"), '"sentence", "title", or "any"'),
}
SEVERITIES = (("error", "warning", "review", "allow"), '"error", "warning", "review", or "allow"')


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
    except (OSError, json.JSONDecodeError) as exc:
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
        elif not isinstance(item["entries"], list):
            yield f'{where}: "entries" must be a list'
        else:
            if item["severity"] not in SEVERITIES[0]:
                yield f'{where}: "severity" must be {SEVERITIES[1]}'
            for index, entry in enumerate(item["entries"], start=1):
                if not isinstance(entry, dict) or not ("term" in entry or {"pattern", "display"} <= set(entry)):
                    yield f'{where}, entry {index}: give "term", or "pattern" and "display"'
                elif entry.get("severity", "error") not in SEVERITIES[0]:
                    yield f'{where}, entry {index}: "severity" must be {SEVERITIES[1]}'
