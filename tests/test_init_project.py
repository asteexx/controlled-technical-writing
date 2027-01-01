"""Tests for scripts/init_project.py.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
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

import init_project  # noqa: E402
from ctw.config import DEFAULT_CONFIG, load_config  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402


def run(repo: Path, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = init_project.main(["--path", str(repo), *args])
    return code, out.getvalue()


def snapshot(repo: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(repo.iterdir()) if path.is_file()}


class InitProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.repo = Path(self.directory.name)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_new_repository(self) -> None:
        self.assertEqual(0, run(self.repo)[0])
        files = snapshot(self.repo)
        self.assertEqual({".controlled-writing.json", "AGENTS.md"}, set(files))
        agents = files["AGENTS.md"].decode("utf-8")
        self.assertTrue(agents.startswith(init_project.START))
        block = agents.split(init_project.START)[1].split(init_project.END)[0].strip("\n").splitlines()
        self.assertLessEqual(len(block), 6)
        config = json.loads(files[".controlled-writing.json"])
        self.assertEqual(set(), set(config) - set(DEFAULT_CONFIG))
        load_config(self.repo / ".controlled-writing.json")

    def test_second_run_gives_the_same_files(self) -> None:
        (self.repo / "AGENTS.md").write_bytes(b"# Agents\r\n\r\nRun the tests before a commit.\r\n")
        (self.repo / "CLAUDE.md").write_bytes(b"Project notes.\n")
        run(self.repo)
        first = snapshot(self.repo)
        code, text = run(self.repo)
        self.assertEqual(0, code)
        self.assertIn("No changes", text)
        self.assertEqual(first, snapshot(self.repo))

    def test_text_outside_the_block_does_not_change(self) -> None:
        before = "# Agents\r\n\r\nRun the tests before a commit.\r\n"
        after = "\r\n## Other rules\r\n\r\nKeep this text.\r\n"
        old_block = f"{init_project.START}\r\nOld text.\r\n{init_project.END}"
        (self.repo / "AGENTS.md").write_bytes((before + old_block + after).encode("utf-8"))
        run(self.repo)
        text = (self.repo / "AGENTS.md").read_bytes().decode("utf-8")
        self.assertTrue(text.startswith(before))
        self.assertTrue(text.endswith(after))
        self.assertNotIn("Old text.", text)
        self.assertIn("\r\n## English, Spanish, and German documents\r\n", text)

    def test_existing_configuration_is_kept(self) -> None:
        (self.repo / ".controlled-writing.json").write_text('{"variant": "en-GB"}\n', encoding="utf-8")
        run(self.repo)
        self.assertEqual('{"variant": "en-GB"}\n', (self.repo / ".controlled-writing.json").read_text(encoding="utf-8"))

    def test_claude_md_is_not_created(self) -> None:
        run(self.repo)
        self.assertFalse((self.repo / "CLAUDE.md").exists())

    def test_claude_md_with_import_is_not_changed(self) -> None:
        (self.repo / "CLAUDE.md").write_text("@AGENTS.md\n\nMore notes.\n", encoding="utf-8")
        run(self.repo)
        self.assertEqual("@AGENTS.md\n\nMore notes.\n", (self.repo / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_dry_run_writes_nothing(self) -> None:
        (self.repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
        before = snapshot(self.repo)
        code, text = run(self.repo, "--dry-run")
        self.assertEqual(0, code)
        self.assertEqual(before, snapshot(self.repo))
        self.assertIn("+" + init_project.START, text)
        self.assertIn("Create .controlled-writing.json", text)

    def test_broken_markers_stop_the_script(self) -> None:
        (self.repo / "AGENTS.md").write_text(f"# Agents\n\n{init_project.START}\nNo end marker.\n", encoding="utf-8")
        before = snapshot(self.repo)
        self.assertEqual(2, run(self.repo)[0])
        self.assertEqual(before, snapshot(self.repo))

    def test_block_has_no_linter_errors(self) -> None:
        run(self.repo)
        text = (self.repo / "AGENTS.md").read_text(encoding="utf-8")
        config = dict(DEFAULT_CONFIG)
        found = Linter(Lexicon(config), config, "standard").run(Path("AGENTS.md"), text)
        self.assertEqual([], [f"{f.rule} {f.message}" for f in found if f.severity == "error"])


if __name__ == "__main__":
    unittest.main()
