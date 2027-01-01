#!/usr/bin/env python3
"""Release gate of the skill: deterministic checks (level G) of the outputs of the evaluation tasks.

Usage:
    python evaluation/gate.py task TASK                     Print the text of a task for a writer.
    python evaluation/gate.py check RUN_DIR --label LABEL [--attempt N] [--skill DIR]
                                  [--opened-skill yes|no] [--tokens N] [--record] [--format text|json]
    python evaluation/gate.py compare OLD_LABEL NEW_LABEL [--baseline LABEL] [--runs 3]

The tasks are in tasks.md. Their checks are in tasks.json. Do not show tasks.json to the writers.
The checks do not use the scripts of the skill, so a writer cannot pass them only by running these scripts.

check: RUN_DIR has one file for each task: task-01.md, task-02.md, and so on. The command checks each
    file. With --record, it adds one record for each task to ledger.jsonl: the label, the attempt, the
    result, the version and the SHA-256 hash of the skill folder (--skill DIR), opened_skill, and the
    tokens. An unknown number of tokens is recorded as unknown ("tokens_known": false), never as zero.
compare: for each task, the pass rate of OLD_LABEL and NEW_LABEL in the ledger. A task passes for a
    label if at least 2 of 3 attempts pass (two thirds of the attempts).
    REGRESSION  The task passed for OLD_LABEL and does not pass for NEW_LABEL.
    IMPROVED    The task did not pass for OLD_LABEL and passes for NEW_LABEL.
    UNCOVERED   No attempt of any label passes. The check or the task does not separate the versions.
    INCOMPLETE  A label has fewer attempts than --runs (default 3) for the task.
    Records with "opened_skill": false for a skill label, or true for the baseline label, are not used.

Exit codes:
    check:   0 = all tasks pass, 1 = a task does not pass, 2 = incorrect command or file
    compare: 0 = PASS, 1 = FAIL (a regression) or INCOMPLETE, 2 = incorrect command or file

Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

EVALUATION = Path(__file__).resolve().parent
SKILL_DIR = EVALUATION.parent
TASKS_JSON = EVALUATION / "tasks.json"
TASKS_MD = EVALUATION / "tasks.md"
LEDGER = EVALUATION / "ledger.jsonl"
NOT_INSTALLED = {"tests", "planning", "evaluation", "__pycache__", ".git"}
CHECK_KEYS = {"type", "must", "must_not", "order", "max_growth", "at_least", "approved", "comments"}
TASK_TYPES = {"write", "rewrite", "review", "update"}
SECTION_RE = re.compile(r"^## (task-\d\d)\s*$", re.M)


class UsageError(Exception):
    """A file or the command cannot be used."""


# ---- Tasks ------------------------------------------------------------------------------------


def task_texts(path: Path = TASKS_MD) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    text = re.sub(r"(?m)^<!--\s*ctw-ignore-(?:start|end)\s*-->\s*$", "", text)
    matches = list(SECTION_RE.finditer(text))
    return {
        match.group(1): text[match.end() : matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip() + "\n"
        for i, match in enumerate(matches)
    }


def compile_item(item, where: str) -> re.Pattern:
    """A text, a list of texts (one is enough), or {"regex": ...}. Case is ignored."""
    if isinstance(item, list):
        if not item:
            raise UsageError(f"{where}: empty list")
        return re.compile("|".join(f"(?:{compile_item(part, where).pattern})" for part in item), re.I)
    if isinstance(item, dict):
        pattern = item.get("regex")
        if not isinstance(pattern, str) or not pattern:
            raise UsageError(f"{where}: an object needs the key \"regex\"")
    elif isinstance(item, str) and item.strip():
        pattern = re.escape(" ".join(item.split())).replace(r"\ ", r"\s+")
        if item[0].isalpha():
            pattern = r"(?<![A-Za-z0-9_])" + pattern
        if item[-1].isalpha():
            pattern += r"(?![A-Za-z0-9_])"
    else:
        raise UsageError(f"{where}: {item!r} is not a text, a list, or a regex")
    if any(ord(char) < 32 and char not in "\t" for char in pattern):
        raise UsageError(f"{where}: the pattern has a control character. Write \\\\b, not \\b, in JSON.")
    try:
        return re.compile(pattern, re.I)
    except re.error as exc:
        raise UsageError(f"{where}: the pattern does not compile: {exc}") from exc


def load_tasks(path: Path = TASKS_JSON, texts_path: Path = TASKS_MD) -> dict[str, dict]:
    """Read and validate the checks. Each task needs a section in tasks.md."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    tasks = data.get("tasks")
    if not isinstance(tasks, dict) or not tasks:
        raise UsageError(f"{path}: no tasks")
    texts = task_texts(texts_path)
    for task, spec in tasks.items():
        where = f"{path.name}: {task}"
        if task not in texts:
            raise UsageError(f"{where}: no section \"## {task}\" in {texts_path.name}")
        unknown = set(spec) - CHECK_KEYS
        if unknown:
            raise UsageError(f"{where}: unknown keys {', '.join(sorted(unknown))}")
        if spec.get("type") not in TASK_TYPES:
            raise UsageError(f"{where}: type must be one of {', '.join(sorted(TASK_TYPES))}")
        for key in ("must", "must_not"):
            for index, item in enumerate(spec.get(key, [])):
                compile_item(item, f"{where}: {key}[{index}]")
        for index, sequence in enumerate(spec.get("order", [])):
            items = sequence.get("items") if isinstance(sequence, dict) else None
            if not isinstance(items, list) or len(items) < 2:
                raise UsageError(f"{where}: order[{index}] needs \"items\" with two or more items")
            for number, item in enumerate(items):
                compile_item(item, f"{where}: order[{index}].items[{number}]")
        if "at_least" in spec:
            rule = spec["at_least"]
            if not isinstance(rule.get("min"), int) or not isinstance(rule.get("of"), list) or rule["min"] > len(rule["of"]):
                raise UsageError(f"{where}: at_least needs \"min\" and a longer list \"of\"")
            for index, item in enumerate(rule["of"]):
                compile_item(item, f"{where}: at_least.of[{index}]")
        if "approved" in spec:
            rule = spec["approved"]
            if not isinstance(rule, dict) or set(rule) - {"file", "changed", "reason"} or not {"file", "changed"} <= set(rule):
                raise UsageError(f"{where}: approved needs \"file\" and \"changed\"")
            kept, gaps = approved_lines(rule)
            if not kept or not gaps:
                raise UsageError(f"{where}: approved: the two files need common lines and at least one new or changed part")
        if "comments" in spec:
            rule = spec["comments"]
            separator = rule.get("separator")
            if not isinstance(separator, str) or not separator.strip() or separator not in texts[task]:
                raise UsageError(f"{where}: comments needs a \"separator\" that the text of the task gives")
            if not rule.get("must") and "at_least" not in rule:
                raise UsageError(f"{where}: comments needs \"must\" or \"at_least\"")
            for index, item in enumerate(rule.get("must", [])):
                compile_item(item, f"{where}: comments.must[{index}]")
            if "at_least" in rule:
                limit = rule["at_least"]
                if not isinstance(limit.get("min"), int) or not isinstance(limit.get("of"), list) or limit["min"] > len(limit["of"]):
                    raise UsageError(f"{where}: comments.at_least needs \"min\" and a longer list \"of\"")
                for index, item in enumerate(limit["of"]):
                    compile_item(item, f"{where}: comments.at_least.of[{index}]")
        if "max_growth" in spec and "---" not in texts[task]:
            raise UsageError(f"{where}: max_growth needs a source text after \"---\" in the task")
        if not any(key in spec for key in ("must", "order", "at_least")):
            raise UsageError(f"{where}: the task has no positive check")
    return tasks


# ---- Checks -----------------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Remove bold and code markers, and normalize white space."""
    return " ".join(text.replace("**", "").replace("`", "").split())


def prose_words(text: str) -> int:
    """Words of the prose: fenced code and headings do not count, inline code counts as one word."""
    text = re.sub(r"(?ms)^\s*(`{3,}|~{3,}).*?^\s*\1\s*$", " ", text)
    text = re.sub(r"`[^`\n]*`", "X", text)
    text = re.sub(r"(?m)^#{1,6} .*$", " ", text)
    return len(re.findall(r"[A-Za-z0-9][\w'./:+-]*", text))


def label_of(item) -> str:
    if isinstance(item, list):
        return " | ".join(label_of(part) for part in item)
    if isinstance(item, dict):
        return "regex " + item["regex"]
    return str(item)


def document_lines(text: str) -> list[str]:
    """The lines that are not empty. The number of a list item does not count: a new step changes it."""
    return [re.sub(r"^(\s*)\d+\.(?=\s)", r"\1#.", line.rstrip()) for line in text.splitlines() if line.strip()]


def approved_lines(rule: dict) -> tuple[list[str], set[int]]:
    """The approved lines that the changed document keeps, and the gaps that have a new or changed part.

    Gap N is the place before the kept line N. The last gap is the place after the last kept line.
    """
    texts = []
    for key in ("file", "changed"):
        path = EVALUATION / rule[key]
        try:
            texts.append(document_lines(path.read_text(encoding="utf-8")))
        except OSError as exc:
            raise UsageError(f"cannot read {path}: {exc}") from exc
    approved, changed = texts
    kept: list[str] = []
    gaps: set[int] = set()
    end = 0
    # The last block has the size 0 and gives the end of the document.
    for _, start, size in difflib.SequenceMatcher(None, approved, changed, autojunk=False).get_matching_blocks():
        if start > end:
            gaps.add(len(kept))
        kept += changed[start : start + size]
        end = start + size
    return kept, gaps


def check_approved(rule: dict, document: str) -> list[str]:
    """Compare a document with its approved text, line by line, as a diff does (UPD-01)."""
    kept, gaps = approved_lines(rule)
    lines = document_lines(document)
    positions = []
    lost = []
    start = 0
    for line in kept:
        if line in lines[start:]:
            start = lines.index(line, start) + 1
            positions.append(start - 1)
        else:
            lost.append(line)
    if lost:
        return [f"approved: {len(lost)} of {len(kept)} approved lines changed, moved, or removed, for example \"{lost[0][:80]}\""]
    added = []
    previous = -1
    for gap, position in enumerate(positions + [len(lines)]):
        if gap not in gaps:
            added += lines[previous + 1 : position]
        previous = position
    return [f"approved: {len(added)} lines added to the approved text, for example \"{added[0][:80]}\""] if added else []


def split_comments(output: str, separator: str) -> tuple[str, str]:
    """The document, and the comments of the writer after the separator line."""
    for match in re.finditer(r"(?m)^.*$", output):
        if match.group(0).strip(" \t\r*`#") == separator.strip():
            return output[: match.start()], output[match.end() :]
    return output, ""


def check_output(spec: dict, output: str, task_text: str = "") -> list[str]:
    """Return the failed checks of one output. An empty list means that the task passes."""
    failed = []
    if "comments" in spec:
        # The other checks read only the document. A comment can quote a problem of the text.
        rule = spec["comments"]
        output, comments = split_comments(output, rule["separator"])
        report = {"must": rule.get("must", [])}
        if "at_least" in rule:
            report["at_least"] = rule["at_least"]
        failed += [f"comments: {message}" for message in check_output(report, comments)]
    if "approved" in spec:
        failed += check_approved(spec["approved"], output)
    text = normalize(output)
    for item in spec.get("must", []):
        if not compile_item(item, "must").search(text):
            failed.append(f"must: {label_of(item)}")
    for item in spec.get("must_not", []):
        match = compile_item(item, "must_not").search(text)
        if match:
            failed.append(f"must_not: {label_of(item)} (\"{match.group(0)}\")")
    for sequence in spec.get("order", []):
        # The sequence starts at the first match of its first item. A mention before it, for example in
        # a list of prerequisites, does not count. Each other item: its first match after that start.
        items = sequence["items"]
        anchor = compile_item(items[0], "order").search(text)
        if not anchor:
            failed.append(f"order: not found: {label_of(items[0])}")
            continue
        positions = [anchor.start()]
        for item in items[1:]:
            match = compile_item(item, "order").search(text, anchor.start())
            positions.append(match.start() if match else None)
        if None in positions:
            missing = [label_of(item) for item, position in zip(items, positions) if position is None]
            failed.append(f"order: not found after {label_of(items[0])}: {', '.join(missing)}")
        elif positions != sorted(positions):
            failed.append(f"order: {' -> '.join(label_of(item) for item in items)}")
    if "at_least" in spec:
        rule = spec["at_least"]
        hits = sum(1 for item in rule["of"] if compile_item(item, "at_least").search(text))
        if hits < rule["min"]:
            failed.append(f"at_least: {hits} of {len(rule['of'])} found, minimum {rule['min']}")
    if "max_growth" in spec:
        source = task_text.split("---", 1)[1] if "---" in task_text else ""
        limit = prose_words(source) * (1 + spec["max_growth"] / 100)
        if prose_words(output) > limit:
            failed.append(
                f"max_growth: {prose_words(output)} words, limit {int(limit)} "
                f"({spec['max_growth']} % over {prose_words(source)})"
            )
    return failed


def check_run(run_dir: Path, tasks: dict[str, dict], texts: dict[str, str]) -> dict[str, list[str]]:
    results = {}
    for task, spec in sorted(tasks.items()):
        path = run_dir / f"{task}.md"
        if not path.is_file():
            results[task] = [f"missing: {path.name}"]
            continue
        results[task] = check_output(spec, path.read_text(encoding="utf-8"), texts[task])
    return results


# ---- Ledger -----------------------------------------------------------------------------------


def skill_hash(folder: Path) -> str:
    """SHA-256 of the files that the installation copies: path and content of each file."""
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if not path.is_file() or relative.parts[0] in NOT_INSTALLED or "__pycache__" in relative.parts:
            continue
        digest.update(relative.as_posix().encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def skill_version(folder: Path) -> str | None:
    path = folder / "CHANGELOG.md"
    if not path.is_file():
        return None
    match = re.search(r"^## (\d+\.\d+\.\d+), ", path.read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else None


def read_ledger(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise UsageError(f"{path}:{number}: not JSON: {exc}") from exc
    return records


def compare(records: list[dict], old: str, new: str, baseline: str | None, runs: int) -> tuple[str, list[dict], list[str]]:
    notes = []
    used = []
    for record in records:
        opened = record.get("opened_skill")
        if record.get("label") == baseline and opened is True:
            notes.append(f"Not used: {baseline} {record.get('task')} attempt {record.get('attempt')} opened the skill (contaminated).")
            continue
        if record.get("label") in (old, new) and opened is False:
            notes.append(f"Not used: {record['label']} {record.get('task')} attempt {record.get('attempt')} did not open the skill.")
            continue
        used.append(record)
    labels = [label for label in (old, new, baseline) if label]
    counts: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for record in used:
        if record.get("label") in labels:
            counts[(record["label"], record["task"])].append(bool(record.get("passed")))
    tasks = sorted({task for (_, task) in counts})
    rows = []
    for task in tasks:
        row = {"task": task}
        for label in labels:
            results = counts.get((label, task), [])
            row[label] = f"{sum(results)} of {len(results)}"
        old_results, new_results = counts.get((old, task), []), counts.get((new, task), [])
        passes = lambda results: 3 * sum(results) >= 2 * len(results) and bool(results)  # noqa: E731
        if len(old_results) < runs or len(new_results) < runs:
            row["status"] = "INCOMPLETE"
        elif not any(any(counts.get((label, task), [])) for label in labels):
            row["status"] = "UNCOVERED"
        elif passes(old_results) and not passes(new_results):
            row["status"] = "REGRESSION"
        elif not passes(old_results) and passes(new_results):
            row["status"] = "IMPROVED"
        else:
            row["status"] = "SAME"
        rows.append(row)
    statuses = {row["status"] for row in rows}
    if not rows:
        verdict = "INCOMPLETE"
        notes.append(f"The ledger has no records of {old} and {new}.")
    elif "REGRESSION" in statuses:
        verdict = "FAIL"
    elif "INCOMPLETE" in statuses:
        verdict = "INCOMPLETE"
    else:
        verdict = "PASS"
    for label in labels:
        tokens = [r for r in used if r.get("label") == label]
        known = [r["tokens"] for r in tokens if r.get("tokens_known")]
        if tokens:
            mean = f"mean {sum(known) / len(known):,.0f}" if known else "no value"
            note = f"Tokens of {label}: known for {len(known)} of {len(tokens)} records, {mean}."
            costs = [r["cost_units"] for r in tokens if r.get("cost_units") is not None]
            calls = [r["api_calls"] for r in tokens if r.get("api_calls") is not None]
            if costs:
                note += f" Cost units: mean {sum(costs) / len(costs):,.0f}."
            colds = [r["cold_cost_units"] for r in tokens if r.get("cold_cost_units") is not None]
            if colds:
                note += f" Cold cost units: known for {len(colds)} of {len(tokens)} records, mean {sum(colds) / len(colds):,.0f}."
            if calls:
                note += f" API calls: mean {sum(calls) / len(calls):.1f}."
            notes.append(note)
    return verdict, rows, notes


# ---- Command line -----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release gate: deterministic checks of the evaluation tasks.")
    parser.add_argument("--tasks", type=Path, default=TASKS_JSON, help=argparse.SUPPRESS)
    parser.add_argument("--texts", type=Path, default=TASKS_MD, help=argparse.SUPPRESS)
    parser.add_argument("--ledger", type=Path, default=LEDGER, help="default: evaluation/ledger.jsonl")
    commands = parser.add_subparsers(dest="command", required=True)
    task = commands.add_parser("task", help="print the text of a task for a writer")
    task.add_argument("task")
    check = commands.add_parser("check", help="check the outputs of one run")
    check.add_argument("run_dir", type=Path)
    check.add_argument("--label", required=True, help="the arm, for example skill-1.0.0 or baseline")
    check.add_argument("--attempt", type=int, default=1)
    check.add_argument("--skill", type=Path, help="skill folder of the run: its version and hash go to the ledger")
    check.add_argument("--opened-skill", choices=["yes", "no"], help="result of audit_transcript.py")
    check.add_argument("--tokens", type=int, help="tokens of the writer, if known")
    check.add_argument(
        "--audit", type=Path, metavar="FILE",
        help="JSON output of audit_transcript.py: gives opened_skill, tokens, cost units, and API calls",
    )
    check.add_argument("--record", action="store_true", help="add the results to the ledger")
    check.add_argument(
        "--only", action="append", metavar="TASK",
        help="check and record only this task, for a run of one task; give it again for more tasks",
    )
    check.add_argument("--format", choices=["text", "json"], default="text")
    comp = commands.add_parser("compare", help="compare two labels in the ledger")
    comp.add_argument("old")
    comp.add_argument("new")
    comp.add_argument("--baseline")
    comp.add_argument("--runs", type=int, default=3)
    comp.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        if args.command == "task":
            texts = task_texts(args.texts)
            if args.task not in texts:
                raise UsageError(f"no task {args.task}. Tasks: {', '.join(sorted(texts))}")
            print(texts[args.task], end="")
            return 0
        if args.command == "check":
            tasks, texts = load_tasks(args.tasks, args.texts), task_texts(args.texts)
            if not args.run_dir.is_dir():
                raise UsageError(f"folder not found: {args.run_dir}")
            if args.skill is not None and not (args.skill / "SKILL.md").is_file():
                raise UsageError(f"{args.skill} has no SKILL.md")
            if args.only:
                unknown = sorted(set(args.only) - set(tasks))
                if unknown:
                    raise UsageError(f"no task {', '.join(unknown)}. Tasks: {', '.join(sorted(tasks))}")
                tasks = {name: spec for name, spec in tasks.items() if name in args.only}
            results = check_run(args.run_dir, tasks, texts)
            cost = cold = calls = None
            if args.audit is not None:
                if args.tokens is not None or args.opened_skill is not None:
                    raise UsageError("give --audit, or --tokens and --opened-skill, not both")
                try:
                    audit = json.loads(args.audit.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise UsageError(f"cannot read {args.audit}: {exc}") from exc
                args.opened_skill = "yes" if audit.get("opened_skill") else "no"
                args.tokens = audit.get("processed_tokens")
                cost, cold, calls = audit.get("cost_units"), audit.get("cold_cost_units"), audit.get("api_calls")
            if args.record:
                version = skill_version(args.skill) if args.skill else None
                digest = skill_hash(args.skill) if args.skill else None
                with args.ledger.open("a", encoding="utf-8") as ledger:
                    for name, failed in results.items():
                        ledger.write(json.dumps({
                            "date": datetime.date.today().isoformat(), "label": args.label, "attempt": args.attempt,
                            "task": name, "passed": not failed, "failed": failed, "run": args.run_dir.name,
                            "skill_version": version, "skill_sha256": digest,
                            "opened_skill": {"yes": True, "no": False}.get(args.opened_skill),
                            "tokens": args.tokens, "tokens_known": args.tokens is not None,
                            "cost_units": cost, "cold_cost_units": cold, "api_calls": calls,
                        }, ensure_ascii=False) + "\n")
            passed = sum(1 for failed in results.values() if not failed)
            if args.format == "json":
                print(json.dumps({"passed": passed, "tasks": len(results), "results": results}, ensure_ascii=False, indent=2))
            else:
                for name, failed in results.items():
                    print(f"{name}: {'pass' if not failed else 'FAIL'}")
                    for message in failed:
                        print(f"  - {message}")
                print(f"{passed} of {len(results)} tasks pass." + (f" Recorded in {args.ledger}." if args.record else ""))
            return 0 if passed == len(results) else 1
        verdict, rows, notes = compare(read_ledger(args.ledger), args.old, args.new, args.baseline, args.runs)
        if args.format == "json":
            print(json.dumps({"verdict": verdict, "tasks": rows, "notes": notes}, ensure_ascii=False, indent=2))
        else:
            labels = [label for label in (args.old, args.new, args.baseline) if label]
            print("| Task | " + " | ".join(labels) + " | Status |")
            print("|---|" + "---|" * len(labels) + "---|")
            for row in rows:
                print(f"| {row['task']} | " + " | ".join(row[label] for label in labels) + f" | {row['status']} |")
            for note in notes:
                print(note)
            print(f"Gate: {verdict}")
        return 0 if verdict == "PASS" else 1
    except UsageError as exc:
        print(f"gate.py: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
