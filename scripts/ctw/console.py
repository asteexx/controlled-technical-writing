"""The parts of a command that are the same in all scripts: errors, output, and text files."""

from __future__ import annotations

import sys
from pathlib import Path


class UsageError(Exception):
    """The command, a file, or the configuration cannot be used. The command stops with exit code 2."""


def use_utf8_output() -> None:
    """Write UTF-8 to the console. The default encoding of a Windows console does not have all letters."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass  # A test replaced the output, or the output is closed.


def read_text(path: Path) -> str:
    """The text of a UTF-8 file. Bytes that are not UTF-8 give a replacement character."""
    if not path.is_file():
        raise UsageError(f"file not found: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")
