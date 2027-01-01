"""The files that a command checks: folders, the key "exclude" of the configuration, and the changes in git."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from ctw.console import UsageError

TEXT_SUFFIXES = {".md", ".markdown", ".mdx", ".txt"}
SKIP_DIRECTORIES = {"node_modules", "__pycache__", "venv"}


def glob_regex(pattern: str) -> re.Pattern:
    """Translate a glob pattern of the "exclude" key. A pattern without "/" matches a name at any depth."""
    anchored = "/" in pattern.rstrip("/")
    if pattern.endswith("/"):
        pattern += "**"
    pattern = pattern.lstrip("/")
    out = ""
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out += "(?:.*/)?"
            index += 3
        elif pattern.startswith("**", index):
            out += ".*"
            index += 2
        elif pattern[index] == "*":
            out += "[^/]*"
            index += 1
        elif pattern[index] == "?":
            out += "[^/]"
            index += 1
        else:
            out += re.escape(pattern[index])
            index += 1
    if not anchored:
        out = "(?:.*/)?" + out
    return re.compile(out + r"\Z")


def exclude_rules(config: dict) -> list[tuple[bool, re.Pattern]]:
    rules = []
    for pattern in config.get("exclude", []):
        negate = pattern.startswith("!")
        body = pattern[1:] if negate else pattern
        if body:
            rules.append((negate, glob_regex(body)))
    return rules


def is_excluded(relative: str, rules: list[tuple[bool, re.Pattern]]) -> bool:
    """The last rule that matches the file or one of its directories decides. A "!" rule includes the file again."""
    parts = relative.split("/")
    candidates = ["/".join(parts[: index + 1]) for index in range(len(parts))]
    excluded = False
    for negate, regex in rules:
        if any(regex.match(candidate) for candidate in candidates):
            excluded = not negate
    return excluded


def display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def git(*args: str, cwd: Path | None = None) -> str:
    try:
        result = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    except OSError as exc:
        raise UsageError(f"--changed-since needs git: {exc}") from exc
    if result.returncode != 0:
        raise UsageError(f"git {' '.join(args)}: {result.stderr.strip() or 'failed'}")
    return result.stdout


def changed_files(reference: str) -> list[Path]:
    """Text files that changed since the merge base of REF and HEAD, with uncommitted and untracked files."""
    root = Path(git("rev-parse", "--show-toplevel").strip())
    base = git("merge-base", reference, "HEAD", cwd=root).strip()
    names = git("diff", "--name-only", "-z", "--diff-filter=ACMR", base, cwd=root).split("\0")
    names += git("ls-files", "--others", "--exclude-standard", "-z", cwd=root).split("\0")
    files = []
    for name in sorted({n for n in names if n}):
        path = root / name
        if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
            files.append(path)
    return files


def expand(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            for candidate in sorted(path.rglob("*")):
                relative = candidate.relative_to(path).parts
                if any(part.startswith(".") or part in SKIP_DIRECTORIES for part in relative[:-1]):
                    continue
                if candidate.is_file() and candidate.suffix.lower() in TEXT_SUFFIXES:
                    files.append(candidate)
        elif path.is_file():
            files.append(path)
        else:
            raise UsageError(f"file not found: {path}")
    return files


def inside(path: Path, limits: list[Path]) -> bool:
    resolved = path.resolve()
    for limit in limits:
        limit = limit.resolve()
        if resolved == limit or limit in resolved.parents:
            return True
    return False
