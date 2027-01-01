#!/usr/bin/env python3
"""Install the controlled-technical-writing skill for an agent host.

Usage:
    python scripts/install.py --host claude|codex|copilot|cursor [HOST ...] [--project PATH]
                              [--uninstall] [--dry-run]

The script copies the skill folder without tests/, planning/, and evaluation/ to the skills folder of
each host.
Default: user level (all projects of the user). With --project PATH: the repository at PATH.

| Host    | User level           | Project level    |
|---------|----------------------|------------------|
| claude  | ~/.claude/skills     | .claude/skills   |
| codex   | ~/.agents/skills     | .agents/skills   |
| copilot | ~/.copilot/skills    | .github/skills   |
| cursor  | ~/.cursor/skills     | .cursor/skills   |

The folders come from the documentation of each host, read on 2026-11-20 (URLs in HOSTS below).
For Claude Code, the variable CLAUDE_CONFIG_DIR replaces ~/.claude. The documentation of Codex and
Cursor gives no Windows path. On Windows, the script uses the home folder of the user for them.

The script replaces an earlier installation of this skill. It does not change a folder that has a
different skill or no SKILL.md.

Exit codes:
    0  Done, or nothing to change.
    2  The command is not correct, the skill is not valid, or a target folder is not safe to change.

Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctw.console import use_utf8_output  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".gitignore", ".DS_Store")
TOP_LEVEL_IGNORE = {"tests", "planning", "evaluation"}
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION_RE = re.compile(r"^## (\d+\.\d+\.\d+), (\d{4}-\d{2}-\d{2})$", re.M)
MAX_NAME = 64
MAX_DESCRIPTION = 1024
RETRIES = 4

HOSTS = {
    "claude": {
        "user": (".claude", "skills"),
        "project": (".claude", "skills"),
        "docs": "https://code.claude.com/docs/en/skills",
    },
    "codex": {
        "user": (".agents", "skills"),
        "project": (".agents", "skills"),
        "docs": "https://developers.openai.com/codex/skills",
        "windows_note": True,
    },
    "copilot": {
        "user": (".copilot", "skills"),
        "project": (".github", "skills"),
        "docs": "https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills",
    },
    "cursor": {
        "user": (".cursor", "skills"),
        "project": (".cursor", "skills"),
        "docs": "https://cursor.com/docs/context/skills",
        "windows_note": True,
    },
}


class InstallError(Exception):
    """The skill or a target folder cannot be used."""


def front_matter(text: str) -> dict[str, str]:
    """Read the simple keys of the YAML front matter: plain values and folded or literal blocks."""
    match = re.match(r"---\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", text, re.S)
    if not match:
        return {}
    values: dict[str, str] = {}
    lines = match.group(1).splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        key = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        index += 1
        if not key:
            continue
        value = key.group(2).strip()
        if value in (">", ">-", "|", "|-", ">+", "|+"):
            block = []
            while index < len(lines) and (lines[index].startswith((" ", "\t")) or not lines[index].strip()):
                block.append(lines[index].strip())
                index += 1
            value = " ".join(part for part in block if part)
        values[key.group(1)] = value.strip("'\"")
    return values


def skill_name(folder: Path) -> str | None:
    path = folder / "SKILL.md"
    if not path.is_file():
        return None
    return front_matter(path.read_text(encoding="utf-8")).get("name")


def validate(folder: Path) -> str:
    """Check the rules of all hosts. Return the name of the skill.

    The name of the source folder can be different, for example "controlled-technical-writing-main"
    from the ZIP file of GitHub. The target folder always gets the name of the skill.
    """
    path = folder / "SKILL.md"
    if not path.is_file():
        raise InstallError(f"{path} not found")
    data = front_matter(path.read_text(encoding="utf-8"))
    name = data.get("name", "")
    description = data.get("description", "")
    if not NAME_RE.match(name) or len(name) > MAX_NAME:
        raise InstallError(f"name \"{name}\": use lowercase letters, digits, and hyphens, not more than {MAX_NAME} characters")
    if not description:
        raise InstallError("the front matter has no description")
    if len(description) > MAX_DESCRIPTION:
        raise InstallError(f"the description has {len(description)} characters (maximum {MAX_DESCRIPTION})")
    return name


def newest_version(folder: Path) -> re.Match[str]:
    """The first heading "## X.Y.Z, YYYY-MM-DD" of CHANGELOG.md. README.md gives the same version (tests)."""
    path = folder / "CHANGELOG.md"
    if not path.is_file():
        raise InstallError(f"{path} not found")
    match = VERSION_RE.search(path.read_text(encoding="utf-8"))
    if not match:
        raise InstallError(f"{path}: no heading of the form \"## 1.2.3, 2026-01-31\"")
    return match


def skill_version(folder: Path) -> str:
    return newest_version(folder).group(1)


def skill_date(folder: Path) -> str:
    return newest_version(folder).group(2)


def skills_folder(host: str, project: Path | None) -> Path:
    config = HOSTS[host]
    if project is not None:
        return project.joinpath(*config["project"])
    if host == "claude" and os.environ.get("CLAUDE_CONFIG_DIR"):
        return Path(os.environ["CLAUDE_CONFIG_DIR"]) / "skills"
    return Path.home().joinpath(*config["user"])


def ignore(directory: str, names: list[str]) -> set[str]:
    ignored = set(IGNORE(directory, names))
    if Path(directory).resolve() == SKILL_DIR:
        ignored |= TOP_LEVEL_IGNORE & set(names)
    return ignored


def remove_tree(path: Path) -> None:
    """Remove a folder. On Windows, clear the read-only attribute that blocks the removal."""

    def retry(function, item, _info) -> None:
        os.chmod(item, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        function(item)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)


def install(target: Path, name: str, dry_run: bool) -> str:
    if target.resolve() == SKILL_DIR:
        return f"Skipped {target}: it is the source folder."
    if target.exists():
        if not target.is_dir() or skill_name(target) != name:
            raise InstallError(f"{target} exists and does not contain the skill \"{name}\". Remove or rename it manually.")
        action = "Replace"
    else:
        action = "Install"
    if dry_run:
        return f"{action} {target} (dry run)"
    target.parent.mkdir(parents=True, exist_ok=True)
    # Copy directly to the target. A host can watch its skills folder and load any folder
    # in it, so the script does not make a temporary folder there.
    for attempt in range(1, RETRIES + 1):
        try:
            if target.exists():
                remove_tree(target)
            shutil.copytree(SKILL_DIR, target, ignore=ignore)
            break
        except PermissionError:
            # A file watcher of the host can lock a file for a short time.
            if attempt == RETRIES:
                raise
            time.sleep(0.5 * attempt)
    return f"{action}d {target}" if action == "Replace" else f"Installed {target}"


def uninstall(target: Path, name: str, dry_run: bool) -> str:
    if target.resolve() == SKILL_DIR:
        raise InstallError(f"{target} is the source folder. The script does not remove it.")
    if not target.exists():
        return f"Not installed: {target}"
    if not target.is_dir() or skill_name(target) != name:
        raise InstallError(f"{target} does not contain the skill \"{name}\". The script does not remove it.")
    if dry_run:
        return f"Remove {target} (dry run)"
    remove_tree(target)
    return f"Removed {target}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install the controlled-technical-writing skill for an agent host.",
        epilog="Exit codes: 0 = done, 2 = incorrect command, skill not valid, or target not safe to change.",
    )
    parser.add_argument("--host", nargs="+", choices=sorted(HOSTS), required=True, help="one or more agent hosts")
    parser.add_argument("--project", type=Path, help="install in the repository at PATH, not at user level")
    parser.add_argument("--uninstall", action="store_true", help="remove the skill")
    parser.add_argument("--dry-run", action="store_true", help="show the actions and change nothing")
    args = parser.parse_args(argv)

    use_utf8_output()

    try:
        if args.project is not None and not args.project.is_dir():
            raise InstallError(f"directory not found: {args.project}")
        name = validate(SKILL_DIR)
        version = skill_version(SKILL_DIR)
        for host in dict.fromkeys(args.host):
            target = skills_folder(host, args.project) / name
            action = uninstall if args.uninstall else install
            print(f"{host}: {action(target, name, args.dry_run)}")
            if args.project is None and HOSTS[host].get("windows_note") and os.name == "nt":
                print(f"{host}: the documentation gives no Windows path. The script used the home folder.")
    except (InstallError, OSError) as exc:
        print(f"install.py: {exc}", file=sys.stderr)
        return 2
    if not args.uninstall and not args.dry_run:
        print(f"Version {version}. Start a new session of the host. The host loads skills at the start of a session.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
