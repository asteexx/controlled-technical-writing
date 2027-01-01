"""Unit tests for scripts/ctw/languages/: one module for each language.

Protects: a new language needs its module, one line in ALL, its word lists, and its rules. The other scripts do not
name a language.
Fails when: a language has no word lists or no rules, or a script has a branch for one language.
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from ctw.config import DEFAULT_CONFIG  # noqa: E402
from ctw.languages import ALL, LANGUAGES, by_code  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.page import LintOptions  # noqa: E402


class RegistryTest(unittest.TestCase):
    def test_codes(self) -> None:
        self.assertEqual(("en", "es", "de"), LANGUAGES)
        self.assertEqual(LANGUAGES, tuple(language.code for language in ALL))
        self.assertEqual("German", by_code("de").name)

    def test_each_language_has_word_lists_and_rules(self) -> None:
        """English has the files in the main folders. Each other language has its own folder."""
        codes = set(LANGUAGES) - {"en"}
        self.assertEqual(codes, {path.parent.name for path in (SKILL_DIR / "lexicons").glob("*/words.json")})
        self.assertEqual(codes, {path.parent.name for path in (SKILL_DIR / "references").glob("*/rules.md")})

    def test_scripts_have_no_branch_for_a_language(self) -> None:
        scripts = SKILL_DIR / "scripts"
        for path in sorted(set(scripts.rglob("*.py")) - set((scripts / "ctw" / "languages").glob("*.py"))):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            constants = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)}
            self.assertEqual(set(), constants & (set(LANGUAGES) - {"en"}), path.name)


    def test_scripts_have_no_letters_of_a_language(self) -> None:
        """A pattern with "ÁÉÄÖ" works for the present languages only. The letters are in the module of the language."""
        scripts = SKILL_DIR / "scripts"
        for path in sorted(set(scripts.rglob("*.py")) - set((scripts / "ctw" / "languages").glob("*.py"))):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    letters = {char for char in node.value if char.isalpha() and ord(char) > 127}
                    self.assertEqual(set(), letters, f"{path.name}:{node.lineno}")


class SignalWordTest(unittest.TestCase):
    def test_document_with_the_signal_word_of_another_language(self) -> None:
        """An English document can quote a label of a machine. The words of all languages start a risk notice: limit 25 words."""
        config = dict(DEFAULT_CONFIG)
        sentence = "The " + " ".join(["machine"] * 25) + " stops."
        for word in ("WARNING", "ADVERTENCIA", "GEFAHR"):
            linter = Linter(Lexicon(config), config, "standard", LintOptions(language="en"))
            messages = [f.message for f in linter.run("t.md", f"**{word}:** {sentence}\n") if f.rule == "SEN-01"]
            self.assertEqual([True], ["in a risk notice" in message for message in messages], word)


if __name__ == "__main__":
    unittest.main()
