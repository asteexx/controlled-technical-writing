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
from ctw.config import CONFIG_NAME  # noqa: E402

COMMANDS = {path.stem for path in SCRIPTS.glob("*.py")}
# check.py runs the other commands with --format json.
ALLOWED = {"check": {"lint_text", "check_facts", "check_graph", "check_consistency"}}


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
        elif isinstance(node, ast.ImportFrom):
            # "from ctw import files" names the module after "import". The scripts have no relative imports.
            found |= {f"ctw.{alias.name}" for alias in node.names} if node.module == "ctw" else {node.module or "." * node.level}
    return found


class CommandTest(unittest.TestCase):
    def test_commands_do_not_import_commands(self) -> None:
        for path in sorted(SCRIPTS.glob("*.py")):
            others = imported_modules(path) & COMMANDS
            self.assertEqual(ALLOWED.get(path.stem, set()), others, path.name)


class LayerTest(unittest.TestCase):
    """The imports of the package go down: a module uses only the modules of the layers below it."""

    LAYERS = [{"console"}, {"markdown", "wordcount"}, {"mermaid", "languages", "files", "config"}, {"lint", "facts", "graph"}]
    SAME_LAYER = {("config", "languages")}

    def test_imports_go_down(self) -> None:
        level = {name: index for index, names in enumerate(self.LAYERS) for name in names}
        package = SCRIPTS / "ctw"
        modules = {path.relative_to(package).with_suffix("").parts[0] for path in package.rglob("*.py")} - {"__init__"}
        self.assertEqual(set(level), modules)
        for path in sorted(package.rglob("*.py")):
            part = path.relative_to(package).with_suffix("").parts[0]
            for name in imported_modules(path) if part in level else ():
                self.assertNotIn(name.split(".")[0], COMMANDS, f"{path.name} imports a command")
                if name.startswith("ctw."):
                    other = name.split(".")[1]
                    allowed = other == part or level[other] < level[part] or (part, other) in self.SAME_LAYER
                    self.assertTrue(allowed, f"{path.relative_to(package)} imports {name}")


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
                (target / CONFIG_NAME).write_text(json.dumps(config), encoding="utf-8")
                for name in ("slop.md", "es-slop.md", "de-slop.md", "clean.md"):
                    files.append(Path(shutil.copy(SAMPLES / name, target / name)))
            separate = [finding for path in files for finding in self.lint(path)]
            self.assertGreater(len(separate), 50)
            self.assertEqual(separate, self.lint(*files))


if __name__ == "__main__":
    unittest.main()
