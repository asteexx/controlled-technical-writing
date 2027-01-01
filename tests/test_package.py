"""The structure of scripts/: the commands, and the package ctw with the shared code.

Protects: one place for each rule. A command does not use the code of another command, and the package does not use
the commands.
Fails when: shared code goes back into a command.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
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


if __name__ == "__main__":
    unittest.main()
