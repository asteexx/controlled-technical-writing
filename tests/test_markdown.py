"""Unit tests for scripts/ctw/markdown.py: the code fences of a Markdown text.

Protects: the rules of CommonMark for a code fence, and that all scripts use the same rules.
Fails when: a script reads text in a code block as prose, or prose as code.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import brief  # noqa: E402
import make_ledger  # noqa: E402
from ctw.config import DEFAULT_CONFIG  # noqa: E402
from ctw.facts.text import Text  # noqa: E402
from ctw.facts.tokens import extract_tokens  # noqa: E402
from ctw.languages import detect_language  # noqa: E402
from ctw.languages.spanish import normalize_prose_numbers  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.markdown import fences  # noqa: E402

CASES = {
    "a shorter fence does not close": ("````markdown\n```bash\nls\n```\n````\ntext", [(0, 4, "markdown")]),
    "a line with a language does not close": ("```bash\nls\n```python\n```", [(0, 3, "bash")]),
    "marks around text are inline code": ("```x``` is a mark", []),
    "a quotation with CR LF": ("> ```mermaid\r\n> A\r\n> ```\r", [(0, 2, "mermaid")]),
    "the other mark does not close": ("~~~\n```\n~~~", [(0, 2, "")]),
    "a longer fence closes": ("```\nls\n`````\ntext", [(0, 2, "")]),
    "two fences": ("```\na\n```\n\n~~~SQL x\nb\n~~~", [(0, 2, ""), (4, 6, "sql")]),
    "not closed": ("text\n```\nls", [(1, None, "")]),
}
# The example in the long fence has a shorter fence, two errors of the rules, and a sentence.
NESTED = (
    "# A\n\nRun the job.\n\n````markdown\n```bash\nrm -rf x; y!\n```\nThis is utilized prose!\n````\n\n"
    "The server has 40 GB of memory.\n"
)


def spans(text: str) -> list[tuple[int, int | None, str]]:
    return [(fence.first, fence.last, fence.info) for fence in fences(text.split("\n"))]


class FenceTest(unittest.TestCase):
    def test_rules_of_commonmark(self) -> None:
        for name, (text, expected) in CASES.items():
            with self.subTest(name):
                self.assertEqual(expected, spans(text))

    def test_line_ends_do_not_change_the_fences(self) -> None:
        self.assertEqual(spans(NESTED), spans(NESTED.replace("\n", "\r\n")))


class ScriptsTest(unittest.TestCase):
    """Each script that looks for code blocks gets the same text with a fence in a fence."""

    def test_linter(self) -> None:
        linter = Linter(Lexicon(DEFAULT_CONFIG), DEFAULT_CONFIG, "standard")
        self.assertEqual([], linter.run("test.md", NESTED))

    def test_linter_reports_a_fence_that_the_next_fence_closes(self) -> None:
        """The writer forgot a closing fence. A viewer shows the prose as code, and the linter cannot check it."""
        text = "# A\n\nRun this command:\n\n```bash\nls\n\nThis text is not checked!\n\n```yaml\na: 1\n```\n\nThe end.\n"
        linter = Linter(Lexicon(DEFAULT_CONFIG), DEFAULT_CONFIG, "standard")
        for name, document in (("text", text), ("quotation", "".join(f"> {line}\n" for line in text.splitlines()))):
            with self.subTest(name):
                found = [(f.rule, f.severity, f.line) for f in linter.run("test.md", document)]
                self.assertEqual([("GEN-02", "error", 5)], found)
                self.assertIn("line 10", linter.run("test.md", document)[0].message)

    def test_linter_accepts_marks_in_an_example(self) -> None:
        """A longer fence, the other mark, and inline code in a code block are correct."""
        linter = Linter(Lexicon(DEFAULT_CONFIG), DEFAULT_CONFIG, "standard")
        for body in ("````markdown\n```bash\nls\n```\n````", "~~~markdown\n```bash\nls\n```\n~~~", "```text\n```x``` is code\n```"):
            with self.subTest(body):
                self.assertEqual([], linter.run("test.md", f"# A\n\nAn example:\n\n{body}\n\nThe end.\n"))

    def test_facts(self) -> None:
        text = Text(NESTED)
        found = {(token.kind, token.key) for token in extract_tokens(text, None)}
        self.assertIn(("number", "40 GB"), found)
        self.assertEqual([6, 7, 9], [number for number, _ in text.code_lines])  # Line 8 has no letter.

    def test_ledger(self) -> None:
        self.assertEqual({12}, make_ledger.text_lines(NESTED.split("\n")))

    def test_ledger_has_no_lines_of_a_diagram_in_a_quotation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.md"
            source.write_text("> ```mermaid\n> flowchart TD\n> A[Open the file] --> B[Close the file]\n> ```\n", encoding="utf-8")
            self.assertEqual([], make_ledger.draft([source], None, all_lines=True)["facts"])

    def test_language(self) -> None:
        """English words in a code block do not count. The closing fence can be longer."""
        example = "```text\nthe user and the server are in the list of the file, and the user is not in the list\n`````\n"
        self.assertEqual("es", detect_language("El archivo está en la carpeta de los datos.\n\n" + example))

    def test_numbers_in_code_do_not_change(self) -> None:
        text = "El límite es 1.800.\n\n~~~text\n1.800\n~~~\n"
        self.assertEqual("El límite es 1800.\n\n~~~text\n1.800\n~~~\n", normalize_prose_numbers(text))

    def test_brief(self) -> None:
        """A heading in a code block is not a section of the reference file."""
        text = "# A\n\n````markdown\n```bash\n# Example\n```\n````\n\n## B\n"
        original = brief.file_lines
        brief.file_lines = lambda relative: tuple(text.splitlines())
        try:
            self.assertEqual(["A", "B"], [item[1] for item in brief.sections("a file that only this test uses")])
        finally:
            brief.file_lines = original


if __name__ == "__main__":
    unittest.main()
