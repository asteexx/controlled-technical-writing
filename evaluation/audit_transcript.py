#!/usr/bin/env python3
"""Check in the transcript of a writer agent whether it opened the skill and ran its scripts.

Usage:
    python evaluation/audit_transcript.py TRANSCRIPT [TRANSCRIPT ...] [--expect skill|baseline]
                                          [--skill NAME] [--format text|json]
                                          [--telemetry FILE --run NAME]

TRANSCRIPT is a JSONL file of an agent session, for example the transcript of a subagent. Give all
transcripts of one writer: the main session and its subagents.

The cost units use the price of one input token of Sonnet 5.5 as one unit. The audit takes the model of
each API call from the transcript (MODEL_PRICES). A subagent on a smaller model thus costs less than
the same tokens of the writer. A call without a known model counts with the price of Sonnet.

Compare the cold cost units of runs, not the cost units. A writer that starts at the same time as
another writer can read the system prompt from the cache of that writer: on 2026-11-23, this decreased
the cost of one run by about 45,000 units. The cold cost counts the cache reads of the first call of
each transcript as cache writes.

The writer opened the skill if the transcript has one of these records:
    - a call of the tool Skill for the skill
    - a slash command of the skill (<command-name>/NAME</command-name>)
    - the text "Base directory for this skill:" with the folder of the skill
    - a tool call that reads a file of the skill folder: SKILL.md, references/, assets/, lexicons/
      (also with a shell command such as cat or Get-Content)
The writer ran the linter if a shell command runs lint_text.py. The list of skills in the system
prompt is not a record of the transcript. Both conditions have it, and it does not open the skill.

--expect baseline: the writer must not open the skill and must not run its scripts. Else the run is
    contaminated, and the comparison must not use it.
--expect skill: the writer must open the skill. Else the comparison shows nothing about the skill.
--telemetry FILE --run NAME: write the fields opened_skill, ran_linter, and audit to the run NAME
    (the field "run" or "role") of the telemetry file.

Exit codes:
    0  No expectation, or the expectation is met.
    1  The expectation is not met.
    2  The command or a file is not correct, or a transcript has no JSON record. An empty transcript
       is never a clean result.

Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

SCRIPTS = ("lint_text.py", "check.py", "brief.py", "check_facts.py", "make_ledger.py", "check_consistency.py", "check_graph.py",
           "draw_flow.py")
LINTERS = ("lint_text.py", "check.py")  # check.py runs lint_text.py
SHELL_TOOLS = {"bash", "powershell", "shell", "run_in_terminal"}
SKILL_PARTS = ("SKILL.md", "references/", "assets/", "lexicons/")
USAGE_WEIGHTS = {"input_tokens": 1.0, "cache_creation_input_tokens": 1.25, "cache_read_input_tokens": 0.1, "output_tokens": 5.0}
# Input price of a model family, relative to Sonnet 5.5 ($2 for 1 million input tokens), on 2026-11-24.
# Haiku 5.5 costs $0.10 for a prompt of not more than 100,000 tokens, and $0.50 for a longer prompt.
MODEL_PRICES = {"opus": 2.0, "sonnet": 1.0, "haiku": 0.05}
HAIKU_LONG_PROMPT = (100_000, 0.25)


class UsageError(Exception):
    """A file or the command cannot be used."""


@dataclass
class Evidence:
    file: str
    line: int
    kind: str
    detail: str


@dataclass
class Audit:
    files: list[str] = field(default_factory=list)
    records: int = 0
    opened_skill: bool = False
    ran_linter: bool = False
    scripts: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    # Sum over the API calls of input, cache read, cache write, and output tokens. A message that the
    # transcript repeats (same message id) counts one time. None: the transcript has no usage data.
    processed_tokens: int | None = None
    api_calls: int = 0
    usage: dict = field(default_factory=dict)
    # Cost in input-token equivalents of Sonnet 5.5, with the relative prices of the Claude models:
    # input 1, cache write 1.25, cache read 0.1, output 5, multiplied by the price of the model.
    cost_units: int | None = None
    # The cost units if the first call of each transcript found nothing in the cache: its cache reads
    # count as cache writes. This value does not depend on the cache of another writer.
    cold_cost_units: int | None = None
    # For each model of the transcripts: API calls and cost units. "not known": a call without a model.
    models: dict = field(default_factory=dict)


def model_price(model: str, usage: dict) -> float:
    """The price of the model of one call, relative to Sonnet 5.5. A model that is not known costs 1."""
    family = next((name for name in MODEL_PRICES if name in model.lower()), None)
    if family == "haiku":
        prompt = sum(int(usage.get(key) or 0) for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        if prompt > HAIKU_LONG_PROMPT[0]:
            return HAIKU_LONG_PROMPT[1]
    return MODEL_PRICES.get(family, 1.0)


def normalize(text: str) -> str:
    return text.replace("\\\\", "/").replace("\\", "/")


def texts_of(content) -> list[str]:
    """The text parts of a message content: a string or a list of blocks."""
    if isinstance(content, str):
        return [content]
    result = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                result.append(str(block.get("text", "")))
            elif isinstance(block, dict) and block.get("type") == "tool_result":
                result.extend(texts_of(block.get("content")))
    return result


def tool_calls(content) -> list[tuple[str, dict]]:
    if not isinstance(content, list):
        return []
    return [
        (str(block.get("name", "")), block.get("input") or {})
        for block in content
        if isinstance(block, dict) and block.get("type") == "tool_use"
    ]


def audit(paths: list[Path], skill: str) -> Audit:
    result = Audit()
    folder = re.compile(rf"(?<![\w-]){re.escape(skill)}/(?:{'|'.join(re.escape(p) for p in SKILL_PARTS)})")
    command = re.compile(rf"<command-name>\s*/{re.escape(skill)}\s*</command-name>")
    base = re.compile(rf"Base directory for this skill:\s*\S*{re.escape(skill)}")
    usage_seen: set[str] = set()
    cost = cold_extra = 0.0
    for path in paths:
        first_call = True
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise UsageError(f"cannot read {path}: {exc}") from exc
        records = 0
        result.files.append(str(path))

        def add(number: int, kind: str, detail: str) -> None:
            result.evidence.append(Evidence(str(path), number, kind, detail[:160]))

        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict):
                continue
            records += 1
            message = record.get("message") if isinstance(record.get("message"), dict) else {}
            content = message.get("content")
            usage = message.get("usage")
            if isinstance(usage, dict) and message.get("id") not in usage_seen:
                usage_seen.add(message.get("id") or f"{path}:{number}")
                result.api_calls += 1
                for key in USAGE_WEIGHTS:
                    result.usage[key] = result.usage.get(key, 0) + int(usage.get(key) or 0)
                result.processed_tokens = sum(result.usage.values())
                model = str(message.get("model") or "not known")
                call_cost = model_price(model, usage) * sum(int(usage.get(key) or 0) * weight for key, weight in USAGE_WEIGHTS.items())
                cost += call_cost
                if first_call:
                    first_call = False
                    cached = int(usage.get("cache_read_input_tokens") or 0)
                    weights = USAGE_WEIGHTS["cache_creation_input_tokens"] - USAGE_WEIGHTS["cache_read_input_tokens"]
                    cold_extra += model_price(model, usage) * cached * weights
                result.cost_units = round(cost)
                result.cold_cost_units = round(cost + cold_extra)
                entry = result.models.setdefault(model, {"api_calls": 0, "cost_units": 0.0})
                entry["api_calls"] += 1
                entry["cost_units"] += call_cost
            for text in texts_of(content):
                text = normalize(text)
                if command.search(text):
                    result.opened_skill = True
                    add(number, "slash-command", text.strip())
                if base.search(text):
                    result.opened_skill = True
                    add(number, "skill-loaded", base.search(text).group(0))
            for name, arguments in tool_calls(content):
                serialized = normalize(json.dumps(arguments, ensure_ascii=False))
                if name == "Skill" and re.search(rf"(?<![\w-]){re.escape(skill)}(?![\w-])", serialized):
                    result.opened_skill = True
                    add(number, "skill-tool", serialized)
                    continue
                if folder.search(serialized):
                    result.opened_skill = True
                    add(number, "skill-file", f"{name}: {serialized}")
                if name.lower() in SHELL_TOOLS or name.lower().endswith("__run_in_terminal"):
                    for script in SCRIPTS:
                        if re.search(rf"(?<![\w-]){re.escape(script)}", serialized):
                            if script not in result.scripts:
                                result.scripts.append(script)
                            if script in LINTERS:
                                result.ran_linter = True
                            add(number, "script", f"{name}: {serialized}")
        if records == 0:
            raise UsageError(f"{path}: no JSON record. The transcript is empty or not a transcript.")
        result.records += records
    for entry in result.models.values():
        entry["cost_units"] = round(entry["cost_units"])
    return result


def verdict(result: Audit, expect: str | None) -> tuple[bool, str]:
    if expect == "baseline":
        if result.opened_skill or result.scripts:
            return False, "CONTAMINATED: the baseline writer opened the skill or ran its scripts. Do not use this run."
        return True, "Clean: the baseline writer did not open the skill and did not run its scripts."
    if expect == "skill":
        if not result.opened_skill:
            return False, "NOT OPENED: the skill writer did not open the skill. The run shows nothing about the skill."
        return True, "Opened: the skill writer opened the skill."
    return True, ""


def write_telemetry(path: Path, run: str, result: Audit) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    runs = [entry for entry in data.get("runs", []) if run in (entry.get("run"), entry.get("role"))]
    if len(runs) != 1:
        raise UsageError(f"{path}: {len(runs)} runs have the name or the role \"{run}\". Give a name of exactly one run.")
    runs[0]["opened_skill"] = result.opened_skill
    runs[0]["ran_linter"] = result.ran_linter
    runs[0]["audit"] = {
        "script": "evaluation/audit_transcript.py",
        "date": datetime.date.today().isoformat(),
        "transcripts": [Path(name).name for name in result.files],
        "records": result.records,
        "scripts": result.scripts,
        "processed_tokens": result.processed_tokens,
        "api_calls": result.api_calls,
        "cost_units": result.cost_units,
        "cold_cost_units": result.cold_cost_units,
        "models": result.models,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check in a writer transcript whether the writer opened the skill and ran its scripts.",
        epilog="Exit codes: 0 = expectation met or none, 1 = expectation not met, 2 = incorrect command or file.",
    )
    parser.add_argument("transcripts", nargs="+", type=Path, help="JSONL transcripts of one writer")
    parser.add_argument("--expect", choices=["skill", "baseline"], help="the condition of the writer")
    parser.add_argument("--skill", default="controlled-technical-writing", help="name of the skill folder")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--telemetry", type=Path, metavar="FILE", help="telemetry.json of the case")
    parser.add_argument("--run", metavar="NAME", help="the run in the telemetry file (field run or role)")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        if bool(args.telemetry) != bool(args.run):
            raise UsageError("give --telemetry and --run together")
        result = audit(args.transcripts, args.skill)
        passed, message = verdict(result, args.expect)
        if args.telemetry:
            write_telemetry(args.telemetry, args.run, result)
    except UsageError as exc:
        print(f"audit_transcript.py: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        report = asdict(result)
        report["expect"] = args.expect
        report["passed"] = passed
        report["message"] = message
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for item in result.evidence:
            print(f"{item.file}:{item.line}: {item.kind}: {item.detail}")
        scripts = ", ".join(result.scripts) or "none"
        print(
            f"{result.records} record(s) in {len(result.files)} file(s). Opened the skill: "
            f"{'yes' if result.opened_skill else 'no'}. Scripts: {scripts}. Processed tokens: "
            f"{'not known' if result.processed_tokens is None else f'{result.processed_tokens:,}'}. "
            f"API calls: {result.api_calls}. Cost units: "
            f"{'not known' if result.cost_units is None else f'{result.cost_units:,}'}. Cold cost units: "
            f"{'not known' if result.cold_cost_units is None else f'{result.cold_cost_units:,}'}."
        )
        if len(result.models) > 1:
            print("By model: " + "; ".join(
                f"{name}: {entry['api_calls']} call(s), {entry['cost_units']:,} units" for name, entry in sorted(result.models.items())
            ) + ".")
        if message:
            print(message)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
