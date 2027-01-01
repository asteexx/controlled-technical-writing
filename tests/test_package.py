"""The structure of scripts/: the commands, and the package ctw with the shared code.

Protects: one place for each rule. A command does not use the code of another command, and the package does not use
the commands.
Fails when: shared code goes back into a command.
"""

from __future__ import annotations

import ast
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent / "samples"
SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import lint_text  # noqa: E402

COMMANDS = {path.stem for path in SCRIPTS.glob("*.py")}
# check.py runs the other commands with --format json. make_ledger.py: until the facts are in the package.
ALLOWED = {"check": {"lint_text", "check_facts", "check_graph", "check_consistency"}, "make_ledger": {"check_facts"}}


def imported_modules(path: Path) -> set[str]:
    """The full names of the imported modules, without the imports that only a type checker reads."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skipped = {
        id(item) for node in ast.walk(tree)
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING"
        for item in ast.walk(node)
    }
    found = set()
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


class CommandTest(unittest.TestCase):
    def test_commands_do_not_import_commands(self) -> None:
        for path in sorted(SCRIPTS.glob("*.py")):
            others = imported_modules(path) & (COMMANDS - {"languages"})
            self.assertEqual(ALLOWED.get(path.stem, set()), others, path.name)


class StateTest(unittest.TestCase):
    def lint(self, *files: Path) -> list[dict]:
        output = io.StringIO()
        with redirect_stdout(output):
            lint_text.main([*map(str, files), "--format", "json"])
        return json.loads(output.getvalue())["findings"]

    def test_files_of_one_command_do_not_change_each_other(self) -> None:
        """One command for documents in three languages and with two configurations gives the findings of each document."""
        with tempfile.TemporaryDirectory() as directory:
            files = []
            for folder, config in (("one", {"profile": "strict", "disable": ["VOC-01"]}), ("two", {"extra_abbreviations": ["SLA"]})):
                target = Path(directory) / folder
                target.mkdir()
                (target / lint_text.CONFIG_NAME).write_text(json.dumps(config), encoding="utf-8")
                for name in ("slop.md", "es-slop.md", "de-slop.md", "clean.md"):
                    files.append(Path(shutil.copy(SAMPLES / name, target / name)))
            separate = [finding for path in files for finding in self.lint(path)]
            self.assertGreater(len(separate), 50)
            self.assertEqual(separate, self.lint(*files))


if __name__ == "__main__":
    unittest.main()
