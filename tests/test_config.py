"""Unit tests for scripts/ctw/config.py: the project configuration .controlled-writing.json.

Protects: a mistake in the configuration gives a message that names the key, and exit code 2.
Fails when: a value of the wrong type stops a script with a traceback, or a script ignores it.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import check_consistency  # noqa: E402
import init_project  # noqa: E402
import lint_text  # noqa: E402
from ctw.config import CONFIG_NAME, DEFAULT_CONFIG, load_config  # noqa: E402
from ctw.console import UsageError  # noqa: E402

ENTRY = {"replace": ["x"]}
WORDS = {"rule": "VOC-01", "severity": "error"}
WRONG = [
    ({"disable": "SLP-11"}, '"disable" must be a list of strings'),
    ({"disable": [11]}, '"disable" must be a list of strings'),
    ({"extra_abbreviations": "SLA"}, '"extra_abbreviations" must be a list of strings'),
    ({"permitted_abbreviations": "SLA"}, '"permitted_abbreviations" must be a list of strings or null'),
    ({"identifier_pattern": 5}, '"identifier_pattern" must be a string or null'),
    ({"identifier_pattern": "("}, '"identifier_pattern" does not compile'),
    ({"forbidden_synonyms": {"node": "box"}}, '"forbidden_synonyms" must give a list of strings for each term'),
    ({"forbidden_synonyms": ["node"]}, '"forbidden_synonyms" must give a list of strings for each term'),
    ({"lists": {}}, '"lists" must be a list of word lists'),
    ({"lists": ["words"]}, '"lists" must be a list of word lists'),
    ({"lists": [{"id": "x"}]}, '"lists", list 1: the key "rule" is missing'),
    ({"lists": [{"rule": "VOC-01"}]}, '"lists", list 1: the key "severity" is missing'),
    ({"lists": [WORDS]}, '"lists", list 1: the key "entries" is missing'),
    ({"lists": [{**WORDS, "entries": {}}]}, '"lists", list 1: "entries" must be a list'),
    ({"lists": [{**WORDS, "entries": [{"term": "a"}, ENTRY]}]}, '"lists", list 1, entry 2: give "term", or "pattern" and "display"'),
    ({"lists": [{**WORDS, "entries": [{"pattern": "a"}]}]}, '"lists", list 1, entry 1: give "term", or "pattern" and "display"'),
    ({"lists": [{**WORDS, "severity": "high", "entries": []}]}, '"lists", list 1: "severity" must be "error", "warning", "review", or "allow"'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "severity": "high"}]}]}, '"lists", list 1, entry 1: "severity" must be'),
    ({"lists": [{**WORDS, "entries": [], "modes": "standard"}]}, '"lists", list 1: "modes" must be a list with "standard" or "specification"'),
    ({"lists": [{**WORDS, "entries": [], "modes": ["normal"]}]}, '"lists", list 1: "modes" must be a list with "standard" or "specification"'),
    ({"lists": [{**WORDS, "entries": [], "profiles": "strict"}]}, '"lists", list 1: "profiles" must be a list with "standard" or "strict"'),
    ({"lists": [{**WORDS, "rule": ["VOC-01"], "entries": []}]}, '"lists", list 1: "rule" must be a string'),
    ({"lists": [{**WORDS, "entries": [{"term": 5}]}]}, '"lists", list 1, entry 1: "term" must be a string'),
    ({"lists": [{**WORDS, "entries": [{"pattern": 5, "display": "b"}]}]}, '"lists", list 1, entry 1: "pattern" must be a string'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "note": 5}]}]}, '"lists", list 1, entry 1: "note" must be a string'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "except": "a 2000"}]}]}, '"lists", list 1, entry 1: "except" must be a list of strings'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "replace": "x y"}]}]}, '"lists", list 1, entry 1: "replace" must be a list of strings'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "replace": [1]}]}]}, '"lists", list 1, entry 1: "replace" must be a list of strings'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "forms": 5}]}]}, '"lists", list 1, entry 1: "forms" must be a list of strings'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "profiles": 5}]}]}, '"lists", list 1, entry 1: "profiles" must be a list with'),
    ({"lists": [{**WORDS, "entries": [{"term": "a", "strict_severity": "high"}]}]}, '"lists", list 1, entry 1: "strict_severity" must be'),
    ({"exclude": "docs"}, '"exclude" must be a list of glob patterns'),
    ({"language": ["en"]}, '"language" must be "en", "es", "de", or null'),
    ({"profile": ["strict"]}, '"profile" must be "standard" or "strict"'),
]


class ConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.path = self.root / CONFIG_NAME

    def tearDown(self) -> None:
        self.directory.cleanup()

    def write(self, config: dict) -> Path:
        self.path.write_text(json.dumps(config), encoding="utf-8")
        return self.path

    def test_value_of_the_wrong_type(self) -> None:
        for config, message in WRONG:
            with self.subTest(config=config):
                with self.assertRaises(UsageError) as raised:
                    load_config(self.write(config))
                self.assertIn(message, str(raised.exception))

    def test_command_stops_with_a_message(self) -> None:
        document = self.root / "doc.md"
        document.write_text("The restore takes 15 minutes.\n", encoding="utf-8")
        for config, message in WRONG:
            with self.subTest(config=config):
                self.write(config)
                errors = io.StringIO()
                with redirect_stdout(io.StringIO()), redirect_stderr(errors):
                    self.assertEqual(2, lint_text.main([str(document)]))
                self.assertIn(message, errors.getvalue())

    def test_correct_configurations(self) -> None:
        example = json.loads((SKILL_DIR / "assets" / "controlled-writing.example.json").read_text(encoding="utf-8"))
        entry = {"term": "a", "note": None, "replace": None, "inflect": "verb", "forms": ["as"], "except": ["a 2000"], "profiles": ["strict"]}
        words = {**WORDS, "modes": ["standard"], "profiles": ["standard", "strict"], "entries": [entry, {"pattern": "b+", "display": "b"}]}
        full = {"lists": [words], "forbidden_synonyms": {"node": ["box"]}}
        for config in (DEFAULT_CONFIG, init_project.STARTER_CONFIG, example, full):
            self.assertEqual({**DEFAULT_CONFIG, **config}, load_config(self.write(config)))


    def test_file_with_another_encoding(self) -> None:
        """An editor on Windows can save the file as cp1252."""
        document = self.root / "doc.md"
        document.write_text("The restore takes 15 minutes.\n", encoding="utf-8")
        self.path.write_bytes('{"extra_abbreviations": ["GRÖSSE"]}'.encode("cp1252"))
        for command in (lint_text, check_consistency):
            errors = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(errors):
                self.assertEqual(2, command.main([str(document)]))
            self.assertIn(f"cannot read configuration {self.path.resolve()}", errors.getvalue())


class LanguageOfTheConsistencyCheckTest(unittest.TestCase):
    """The order is the same as in the other scripts: option, marker, configuration, words of the text."""

    # The text is too short: its words do not show that it is Spanish.
    TEXT = "Los tres servidores son:\n\n- Uno\n- Dos\n"

    def found(self, text: str, config: dict | None, *options: str) -> list[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "doc.md"
            path.write_text(text, encoding="utf-8")
            if config is not None:
                (Path(directory) / CONFIG_NAME).write_text(json.dumps(config), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(0, check_consistency.main([str(path), "--format", "json", *options]))
        return [finding["check"] for finding in json.loads(output.getvalue())["findings"]]

    def test_configuration_gives_the_language(self) -> None:
        self.assertEqual([], self.found(self.TEXT, None))
        self.assertEqual(["CON-01"], self.found(self.TEXT, {"language": "es"}))

    def test_marker_and_option_decide_first(self) -> None:
        marker = "<!-- ctw-language: en -->\n\n"
        self.assertEqual([], self.found(marker + self.TEXT, {"language": "es"}))
        self.assertEqual([], self.found(self.TEXT, {"language": "es"}, "--language", "en"))
        self.assertEqual(["CON-01"], self.found(marker + self.TEXT, {"language": "en"}, "--language", "es"))

    def test_wrong_configuration_stops_the_command(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "doc.md"
            path.write_text(self.TEXT, encoding="utf-8")
            (Path(directory) / CONFIG_NAME).write_text('{"disable": "CON-01"}', encoding="utf-8")
            errors = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(errors):
                self.assertEqual(2, check_consistency.main([str(path)]))
        self.assertIn("check_consistency.py: configuration: \"disable\"", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
