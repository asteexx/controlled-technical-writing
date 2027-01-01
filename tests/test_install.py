"""Tests for scripts/install.py.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import install  # noqa: E402

NAME = "controlled-technical-writing"


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_CONFIG_DIR"}
        self.patches = [
            mock.patch.object(install.Path, "home", return_value=self.home),
            mock.patch.dict(os.environ, environment, clear=True),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self) -> None:
        for patch in reversed(self.patches):
            patch.stop()
        self.directory.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = install.main(list(args))
        return code, out.getvalue()

    def test_skill_is_valid(self) -> None:
        self.assertEqual(NAME, install.validate(SKILL_DIR))

    def test_user_level_for_each_host(self) -> None:
        expected = {
            "claude": self.home / ".claude" / "skills",
            "codex": self.home / ".agents" / "skills",
            "copilot": self.home / ".copilot" / "skills",
            "cursor": self.home / ".cursor" / "skills",
        }
        self.assertEqual(0, self.run_cli("--host", *expected)[0])
        for host, folder in expected.items():
            with self.subTest(host=host):
                target = folder / NAME
                self.assertTrue((target / "SKILL.md").is_file())
                self.assertTrue((target / "scripts" / "lint_text.py").is_file())
                self.assertFalse((target / "tests").exists())
                self.assertFalse(list(target.rglob("__pycache__")))

    def test_project_level_for_each_host(self) -> None:
        project = self.root / "repo"
        project.mkdir()
        self.assertEqual(0, self.run_cli("--host", "claude", "codex", "copilot", "cursor", "--project", str(project))[0])
        for folder in (".claude/skills", ".agents/skills", ".github/skills", ".cursor/skills"):
            with self.subTest(folder=folder):
                self.assertTrue((project / folder / NAME / "SKILL.md").is_file())
        self.assertFalse((self.home / ".claude").exists())

    def test_claude_config_dir(self) -> None:
        config = self.root / "claude-config"
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(config)}):
            self.run_cli("--host", "claude")
        self.assertTrue((config / "skills" / NAME / "SKILL.md").is_file())

    def test_second_install_replaces_the_old_files(self) -> None:
        self.run_cli("--host", "claude")
        target = self.home / ".claude" / "skills" / NAME
        (target / "old-file.md").write_text("Old.\n", encoding="utf-8")
        code, text = self.run_cli("--host", "claude")
        self.assertEqual(0, code)
        self.assertIn("Replaced", text)
        self.assertFalse((target / "old-file.md").exists())
        self.assertEqual([NAME], [p.name for p in target.parent.iterdir()])

    def test_uninstall(self) -> None:
        self.run_cli("--host", "cursor")
        target = self.home / ".cursor" / "skills" / NAME
        self.assertTrue(target.exists())
        self.assertEqual(0, self.run_cli("--host", "cursor", "--uninstall")[0])
        self.assertFalse(target.exists())
        self.assertIn("Not installed", self.run_cli("--host", "cursor", "--uninstall")[1])

    def test_other_folder_is_not_changed(self) -> None:
        target = self.home / ".claude" / "skills" / NAME
        target.mkdir(parents=True)
        (target / "notes.md").write_text("My notes.\n", encoding="utf-8")
        self.assertEqual(2, self.run_cli("--host", "claude")[0])
        self.assertEqual(2, self.run_cli("--host", "claude", "--uninstall")[0])
        self.assertEqual(["notes.md"], [p.name for p in target.iterdir()])

    def test_dry_run_changes_nothing(self) -> None:
        code, text = self.run_cli("--host", "claude", "codex", "--dry-run")
        self.assertEqual(0, code)
        self.assertIn("dry run", text)
        self.assertEqual([], list(self.home.iterdir()))

    def copy_of_the_source(self, folder_name: str) -> Path:
        """A copy in the temporary folder. A test must not install next to the real source folder."""
        source = self.root / "download" / folder_name
        shutil.copytree(SKILL_DIR, source, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        return source.resolve()

    def test_source_folder_is_not_replaced(self) -> None:
        source = self.copy_of_the_source(NAME)
        with mock.patch.object(install, "SKILL_DIR", source), \
                mock.patch.object(install, "skills_folder", return_value=source.parent):
            code, text = self.run_cli("--host", "claude")
            self.assertEqual(0, code)
            self.assertIn("source folder", text)
            self.assertEqual(2, self.run_cli("--host", "claude", "--uninstall")[0])
        self.assertTrue((source / "SKILL.md").is_file())
        self.assertTrue((source / "tests").is_dir())

    def test_front_matter_rules(self) -> None:
        folder = self.root / "bad-skill"
        folder.mkdir()
        cases = {
            "name: Bad_Skill\ndescription: x": "lowercase",
            "name: bad-skill": "no description",
            "name: bad-skill\ndescription: >-\n  " + "word " * 300: "maximum 1024",
        }
        for body, message in cases.items():
            (folder / "SKILL.md").write_text(f"---\n{body}\n---\n\n# Skill\n", encoding="utf-8")
            with self.subTest(message=message), self.assertRaises(install.InstallError) as raised:
                install.validate(folder)
            self.assertIn(message, str(raised.exception))

    def test_source_folder_can_have_a_different_name(self) -> None:
        """The ZIP file of GitHub has the folder "controlled-technical-writing-main"."""
        with mock.patch.object(install, "SKILL_DIR", self.copy_of_the_source(f"{NAME}-main")):
            self.assertEqual(0, self.run_cli("--host", "claude")[0])
        skills = self.home / ".claude" / "skills"
        self.assertEqual([NAME], [p.name for p in skills.iterdir()])
        self.assertTrue((skills / NAME / "SKILL.md").is_file())
        self.assertFalse((skills / NAME / "tests").exists())

    def test_installed_copy_runs(self) -> None:
        """The copy has each file that the commands import. The command runs in another folder."""
        (self.root / "doc.md").write_text("# Restore\n\nThe restore takes 15 minutes.\n", encoding="utf-8")
        self.assertEqual(0, self.run_cli("--host", "claude", "--project", str(self.root))[0])
        script = self.root / ".claude" / "skills" / NAME / "scripts" / "check.py"
        result = subprocess.run(
            [sys.executable, str(script), "doc.md", "--source", "doc.md"],
            capture_output=True, text=True, encoding="utf-8", cwd=self.root,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Ran: lint, consistency, facts without ledger.", result.stdout)

    def test_missing_project(self) -> None:
        self.assertEqual(2, self.run_cli("--host", "claude", "--project", str(self.root / "missing"))[0])


if __name__ == "__main__":
    unittest.main()
