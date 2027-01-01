"""The fact ledger: how the document uses each fact of the sources (references/fact-ledger.md)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ctw.console import UsageError
from ctw.facts.text import Text, normalize
from ctw.facts.tokens import Token, extract_tokens
from ctw.languages import by_code, detect_language

LEDGER_KINDS = {"number", "name", "version", "date", "owner", "decision", "other"}
LEDGER_STATUSES = {"used", "omitted", "calculated"}
LEDGER_FIELDS = {"id", "text", "kind", "values", "source", "status", "reason", "basis", "label", "answers"}


@dataclass
class Record:
    id: str
    text: str
    kind: str
    values: list[str]
    source: str
    status: str
    reason: str = ""
    basis: str = ""
    keys: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    file: str = ""
    index: int = 0
    language: str = "en"


def load_ledger(path: Path, identifier_pattern: str | None) -> list[Record]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read ledger {path}: {exc}") from exc
    texts = data.get("facts") if isinstance(data, dict) and isinstance(data.get("facts"), list) else []
    language = detect_language(" ".join(str(f.get("text", "")) for f in texts if isinstance(f, dict)))
    facts = data.get("facts") if isinstance(data, dict) else None
    if not isinstance(facts, list):
        raise UsageError(f"ledger {path} must be a JSON object with a list \"facts\"")
    content_words = by_code(language).facts.content_words
    records = []
    seen: set[str] = set()
    for index, entry in enumerate(facts, start=1):
        where = f"ledger {path}, record {index}"
        if not isinstance(entry, dict):
            raise UsageError(f"{where}: a record must be a JSON object")
        unknown = set(entry) - LEDGER_FIELDS
        if unknown:
            raise UsageError(f"{where}: unknown fields: {', '.join(sorted(unknown))}")
        for name in ("id", "text", "kind", "values", "source", "status"):
            if name not in entry:
                raise UsageError(f"{where}: the field \"{name}\" is missing")
        if entry["kind"] not in LEDGER_KINDS:
            raise UsageError(f"{where}: \"kind\" must be one of {', '.join(sorted(LEDGER_KINDS))}")
        if entry["status"] not in LEDGER_STATUSES:
            raise UsageError(f"{where}: \"status\" must be one of {', '.join(sorted(LEDGER_STATUSES))}")
        if not isinstance(entry["values"], list) or not all(isinstance(v, str) for v in entry["values"]):
            raise UsageError(f"{where}: \"values\" must be a list of strings")
        if entry["id"] in seen:
            raise UsageError(f"{where}: the ID {entry['id']} is used more than once")
        seen.add(entry["id"])
        record = Record(
            id=str(entry["id"]),
            text=str(entry["text"]),
            kind=entry["kind"],
            values=entry["values"],
            source=str(entry["source"]),
            status=entry["status"],
            reason=str(entry.get("reason", "")).strip(),
            basis=str(entry.get("basis", "")).strip(),
            file=str(path),
            index=index,
        )
        for value in record.values:
            for token in extract_tokens(Text(value, language), identifier_pattern):
                record.keys.add(f"{token.kind}:{token.key}")
            record.keys.add(f"text:{' '.join(normalize(value).split())}")
        record.words = content_words(" ".join([record.text, record.basis, record.reason, *record.values]))
        record.language = language
        records.append(record)
    return records


def record_has(record: Record, token: Token) -> bool:
    if f"{token.kind}:{token.key}" in record.keys:
        return True
    if token.kind == "number":
        for key in record.keys:
            if key.startswith("number:"):
                parts = key[7:].split(" ", 1)
                if float(parts[0]) == token.value and (len(parts) == 1 or token.unit in (None, parts[1])):
                    return True
    return f"text:{' '.join(normalize(token.text).split())}" in record.keys
