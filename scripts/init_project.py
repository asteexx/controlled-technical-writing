#!/usr/bin/env python3
"""Set up a repository for the controlled-technical-writing skill.

Usage:
    python scripts/init_project.py [--path REPO] [--dry-run]

Actions:
    1. If the repository root has no .controlled-writing.json, create it with the default settings.
    2. In AGENTS.md, add or replace the block between <!-- CONTROLLED-WRITING:START --> and
       <!-- CONTROLLED-WRITING:END -->. If AGENTS.md does not exist, create it.
    3. If CLAUDE.md exists and does not import @AGENTS.md, add the same block to it.
       The script does not create CLAUDE.md.

The script does not change text outside the block. A second run gives the same files.
With --dry-run, the script shows the changes and writes nothing.

Exit codes:
    0  Done, or nothing to change.
    2  The command or a file is not correct, for example a start marker without an end marker.

Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.console import use_utf8_output  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_NAME = "controlled-technical-writing"
CONFIG_NAME = ".controlled-writing.json"
START = "<!-- CONTROLLED-WRITING:START -->"
END = "<!-- CONTROLLED-WRITING:END -->"

STARTER_CONFIG = {
    "language": None,
    "variant": "en-US",
    "profile": "standard",
    "mode": "standard",
    "permitted_abbreviations": None,
    "extra_abbreviations": [],
    "identifier_pattern": None,
    "forbidden_synonyms": {},
    "lists": [],
    "disable": [],
    "exclude": ["**/skills/controlled-technical-writing/**"],
}


class SetupError(Exception):
    """A file cannot be changed safely."""


def linter_path(repo: Path) -> str:
    """The linter command path: relative if the skill is in the repository, else a placeholder."""
    try:
        relative = (SKILL_DIR / "scripts" / "lint_text.py").relative_to(repo.resolve())
        return relative.as_posix()
    except ValueError:
        return "<skill-directory>/scripts/lint_text.py"


def managed_block(repo: Path, newline: str) -> str:
    lines = [
        START,
        "## English, Spanish, and German documents",
        "",
        f"- Use the skill `{SKILL_NAME}` to write, rewrite, or review English, Spanish, or German documents.",
        f"- Check each Markdown file that you change: `python {linter_path(repo)} FILE`.",
        f"- Project settings of the linter: `{CONFIG_NAME}` in the repository root.",
        END,
    ]
    return newline.join(lines)


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def apply_block(text: str, block: str, name: str) -> str:
    """Add the block at the end, or replace the existing block. Text outside the block stays the same."""
    starts = text.count(START)
    ends = text.count(END)
    if starts == 0 and ends == 0:
        newline = newline_of(text)
        if not text.strip():
            return block + newline
        stripped = text.rstrip("\r\n")
        return stripped + newline + newline + block + newline
    if starts != 1 or ends != 1:
        raise SetupError(f"{name}: the file must have one start marker and one end marker. Correct the file manually.")
    start = text.index(START)
    end = text.index(END)
    if end < start:
        raise SetupError(f"{name}: the end marker is before the start marker. Correct the file manually.")
    return text[:start] + block + text[end + len(END) :]


def imports_agents(text: str) -> bool:
    return any(line.strip() == "@AGENTS.md" or line.strip().startswith("@AGENTS.md ") for line in text.splitlines())


def read(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def plan(repo: Path) -> list[tuple[Path, str | None, str]]:
    """The changes: (path, old text or None for a new file, new text)."""
    changes: list[tuple[Path, str | None, str]] = []
    config = repo / CONFIG_NAME
    if not config.exists():
        changes.append((config, None, json.dumps(STARTER_CONFIG, indent=2) + "\n"))

    agents = repo / "AGENTS.md"
    old = read(agents) if agents.exists() else None
    base = old if old is not None else ""
    new = apply_block(base, managed_block(repo, newline_of(base)), "AGENTS.md")
    if new != old:
        changes.append((agents, old, new))

    claude = repo / "CLAUDE.md"
    if claude.exists():
        old = read(claude)
        if not imports_agents(old):
            new = apply_block(old, managed_block(repo, newline_of(old)), "CLAUDE.md")
            if new != old:
                changes.append((claude, old, new))
    return changes


def describe(change: tuple[Path, str | None, str], repo: Path) -> str:
    path, old, new = change
    name = path.relative_to(repo).as_posix()
    if old is None:
        header = f"Create {name}"
    else:
        header = f"Update {name}"
    diff = difflib.unified_diff(
        (old or "").splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile=f"a/{name}" if old is not None else "/dev/null",
        tofile=f"b/{name}",
    )
    body = "".join(line if line.endswith("\n") else line + "\n" for line in diff)
    return header + "\n" + body.replace("\r", "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Set up a repository for the controlled-technical-writing skill.",
        epilog="Exit codes: 0 = done or nothing to change, 2 = incorrect command or file.",
    )
    parser.add_argument("--path", type=Path, default=Path.cwd(), help="root of the repository (default: current directory)")
    parser.add_argument("--dry-run", action="store_true", help="show the changes and write nothing")
    args = parser.parse_args(argv)

    use_utf8_output()

    repo = args.path
    if not repo.is_dir():
        print(f"init_project.py: directory not found: {repo}", file=sys.stderr)
        return 2
    try:
        changes = plan(repo)
    except (SetupError, OSError, UnicodeDecodeError) as exc:
        print(f"init_project.py: {exc}", file=sys.stderr)
        return 2

    if not changes:
        print("No changes. The repository is already set up.")
        return 0
    for change in changes:
        if args.dry_run:
            print(describe(change, repo))
            continue
        path, old, new = change
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write(new)
        print(f"{'Created' if old is None else 'Updated'} {path.relative_to(repo).as_posix()}")
    if args.dry_run:
        print(f"Dry run: {len(changes)} file(s) to change. No file was written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
