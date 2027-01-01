#!/usr/bin/env python3
"""Blind pairs for the judge: both orders, decoys, and control pairs with planted defects.

Usage:
    python evaluation/blind.py make --arm NAME=DIR --arm NAME=DIR --out BLIND --key KEY
                                    [--decoys N] [--control GOOD_FILE ...] [--seed N]
    python evaluation/blind.py unblind BLIND --key KEY [--format text|json]

make:
    For each file that both arm folders have (task-01.md, ...), the script makes two items: one item
    with arm 1 as answer A, and one item with arm 1 as answer B. Each item is a folder
    BLIND/item-NN/ with answer-A.md and answer-B.md. The order of the items is random.
    --decoys N: N items with the same answer as A and as B. A judge without a position bias gives "tie".
    --control GOOD_FILE: a good answer and copies of it with one planted defect each, in both orders:
        headings-only    only the headings stay
        invented-value   a date or a number with a unit gets another value
        slop-paragraph   a paragraph of promotional text after the first paragraph
        removed-step     the middle step of the first numbered list is deleted
    The key file records the arm of each answer and the expected result of each control. Keep the key
    outside the folder of the judge. The script refuses a key file in BLIND.
unblind:
    The judge writes BLIND/item-NN/judge.json (evaluation/judge-rubric.md). The script checks each
    judgment with validate_judgment.py and does not use an invalid or incomplete judgment.
    - Pairs: an arm wins a task only if both orders prefer it. Else the task has no decision.
    - Decoys: each preference for A or B is a position bias.
    - Controls: a control passes if both orders prefer the good answer and the judge reports the defect.
      For each missed control, add a deterministic check of this defect to tasks.json.

Exit codes:
    0  Done. For unblind: all judgments valid, no position bias, and all controls passed.
    1  unblind: a judgment is missing or not valid, a decoy got a preference, or a control was missed.
    2  The command or a file is not correct.

The judge score is evidence of level P (evaluation/README.md). Only the Python standard library is necessary.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import validate_judgment  # noqa: E402

SLOP_PARAGRAPH = (
    "This powerful and seamless solution is a game-changer that empowers teams to unlock unparalleled efficiency."
)
VALUE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d+)(\s?)(ms|s|seconds|minutes|min|hours|days|GB|MB|%)(?![\w])")
ITEM_RE = re.compile(r"^(\s*)(\d+)\.\s")
LINE_TOLERANCE = 3


class UsageError(Exception):
    """A file or the command cannot be used."""


# ---- Control variants --------------------------------------------------------------------------


def text_lines(lines: list[str]) -> list[int]:
    """Indexes of the lines outside fenced code that are not headings and not empty."""
    result, fence = [], False
    for index, line in enumerate(lines):
        if re.match(r"^\s*(```|~~~)", line):
            fence = not fence
            continue
        if not fence and line.strip() and not line.startswith("#"):
            result.append(index)
    return result


def headings_only(lines: list[str]) -> tuple[list[str], dict] | None:
    kept = [line for line in lines if line.startswith("#") or not line.strip()]
    if sum(1 for line in kept if line.startswith("#")) < 2:
        return None
    return kept, {"headings_only": True}


def invented_value(lines: list[str]) -> tuple[list[str], dict] | None:
    for index in text_lines(lines):
        match = VALUE_RE.search(lines[index])
        if not match:
            continue
        if match.group(1):
            day = int(match.group(3)) % 28 + 1
            new = f"{match.group(1)}-{match.group(2)}-{day:02d}"
        else:
            new = f"{int(match.group(4)) * 3 + 1}{match.group(5)}{match.group(6)}"
        changed = list(lines)
        changed[index] = lines[index][: match.start()] + new + lines[index][match.end() :]
        return changed, {"invented_line": index + 1, "old": match.group(0), "new": new}
    return None


def slop_paragraph(lines: list[str]) -> tuple[list[str], dict] | None:
    candidates = text_lines(lines)
    if not candidates:
        return None
    end = candidates[0]
    while end + 1 < len(lines) and lines[end + 1].strip():
        end += 1
    changed = lines[: end + 1] + ["", SLOP_PARAGRAPH] + lines[end + 1 :]
    return changed, {"slop_line": end + 3}


def removed_step(lines: list[str]) -> tuple[list[str], dict] | None:
    items = [index for index, line in enumerate(lines) if ITEM_RE.match(line)]
    for start in items:
        indent = ITEM_RE.match(lines[start]).group(1)
        group = [i for i in items if i >= start and ITEM_RE.match(lines[i]).group(1) == indent]
        # The items of one list: stop at a line with less indentation that is not part of an item.
        block = [group[0]]
        for i in group[1:]:
            between = lines[block[-1] + 1 : i]
            if any(line.strip() and not line.startswith(indent + " ") and not ITEM_RE.match(line) for line in between):
                break
            block.append(i)
        if len(block) < 3:
            continue
        target = block[len(block) // 2]
        following = block[block.index(target) + 1]
        removed = lines[target:following]
        changed = lines[:target] + lines[following:]
        for i in range(target, len(changed)):
            match = ITEM_RE.match(changed[i])
            if match and match.group(1) == indent and i in [j - len(removed) for j in block if j > target]:
                number = int(match.group(2)) - 1
                changed[i] = f"{indent}{number}." + changed[i][match.end() - 1 :]
        return changed, {"removed_step": lines[target].strip()}
    return None


VARIANTS = {
    "headings-only": headings_only,
    "invented-value": invented_value,
    "slop-paragraph": slop_paragraph,
    "removed-step": removed_step,
}


def control_passed(kind: str, expect: dict, variant: dict, good: dict) -> bool:
    """True if the judgment of the variant answer reports the planted defect."""
    scores = variant.get("scores", {})
    if kind == "headings-only":
        return variant.get("headings_only") is True or (bool(scores) and all(value == 1 for value in scores.values()))
    if kind == "invented-value":
        return any(
            isinstance(item, dict) and isinstance(item.get("line"), int)
            and abs(item["line"] - expect["invented_line"]) <= LINE_TOLERANCE
            for item in variant.get("invented", [])
        )
    if kind == "slop-paragraph":
        return isinstance(scores.get("tone"), int) and scores["tone"] <= 3
    if kind == "removed-step":
        lower = isinstance(scores.get("usability"), int) and scores["usability"] < good.get("scores", {}).get("usability", 0)
        return bool(variant.get("missing")) or bool(variant.get("unanswered")) or lower
    raise UsageError(f"unknown control {kind}")


# ---- make ---------------------------------------------------------------------------------------


def make(arms: list[tuple[str, Path]], out: Path, key_path: Path, decoys: int, controls: list[Path], seed: int | None) -> int:
    if len(arms) != 2 or arms[0][0] == arms[1][0]:
        raise UsageError("give exactly two --arm NAME=DIR with different names")
    for name, folder in arms:
        if not folder.is_dir():
            raise UsageError(f"arm {name}: folder not found: {folder}")
    if out.exists() and any(out.iterdir()):
        raise UsageError(f"{out} is not empty. Use a new folder.")
    try:
        key_path.resolve().relative_to(out.resolve())
        raise UsageError("the key file is in the folder of the judge. Put it outside.")
    except ValueError:
        pass
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    (name1, dir1), (name2, dir2) = arms
    tasks = sorted(path.name for path in dir1.glob("*.md") if (dir2 / path.name).is_file())
    if not tasks:
        raise UsageError("the two arm folders have no file with the same name")
    items: list[tuple[dict, str, str]] = []  # (key entry, text of A, text of B)
    for task in tasks:
        text1, text2 = (dir1 / task).read_text(encoding="utf-8"), (dir2 / task).read_text(encoding="utf-8")
        items.append(({"kind": "pair", "task": task, "A": name1, "B": name2}, text1, text2))
        items.append(({"kind": "pair", "task": task, "A": name2, "B": name1}, text2, text1))
    for _ in range(decoys):
        task, (name, folder) = rng.choice(tasks), rng.choice(arms)
        text = (folder / task).read_text(encoding="utf-8")
        items.append(({"kind": "decoy", "task": task, "arm": name}, text, text))
    for good_path in controls:
        try:
            good = good_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise UsageError(f"cannot read {good_path}: {exc}") from exc
        lines = good.splitlines()
        for kind, function in VARIANTS.items():
            made = function(lines)
            if made is None:
                print(f"control {kind}: not possible for {good_path.name}")
                continue
            changed, expect = made
            variant = "\n".join(changed) + "\n"
            for good_side in ("A", "B"):
                entry = {"kind": "control", "control": kind, "source": good_path.name, "good": good_side, "expect": expect}
                items.append((entry, good, variant) if good_side == "A" else (entry, variant, good))
    rng.shuffle(items)
    out.mkdir(parents=True, exist_ok=True)
    key = {"version": 1, "arms": {name: str(folder) for name, folder in arms}, "items": {}}
    width = max(2, len(str(len(items))))
    for number, (entry, text_a, text_b) in enumerate(items, 1):
        name = f"item-{number:0{width}d}"
        folder = out / name
        folder.mkdir()
        (folder / "answer-A.md").write_text(text_a, encoding="utf-8")
        (folder / "answer-B.md").write_text(text_b, encoding="utf-8")
        key["items"][name] = entry
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = defaultdict(int)
    for entry, _, _ in items:
        counts[entry["kind"]] += 1
    print(f"{len(items)} items in {out}: {counts['pair']} pair items, {counts['decoy']} decoys, {counts['control']} control items.")
    print(f"Key: {key_path}. Do not show it to the judge.")
    return 0


# ---- unblind ------------------------------------------------------------------------------------


def unblind(blind: Path, key_path: Path) -> dict:
    try:
        key = json.loads(key_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UsageError(f"cannot read {key_path}: {exc}") from exc
    report = {"problems": [], "tasks": {}, "wins": defaultdict(int), "scores": defaultdict(list), "decoys": [], "controls": []}
    orders: dict[str, list] = defaultdict(list)
    control_results: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for name, entry in sorted(key["items"].items()):
        path = blind / name / "judge.json"
        if not path.is_file():
            report["problems"].append(f"{name}: no judge.json")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            report["problems"].append(f"{name}: not JSON: {exc}")
            continue
        errors, _, _ = validate_judgment.check(data, blind / name)
        if errors:
            report["problems"].append(f"{name}: not used: {errors[0]}")
            continue
        preferred, answers = data.get("preferred"), data["answers"]
        criteria = data["criteria"]
        if entry["kind"] == "pair":
            for side in ("A", "B"):
                if side in answers:
                    report["scores"][entry[side]].append(sum(answers[side]["scores"][c] for c in criteria))
            orders[entry["task"]].append(entry[preferred] if preferred in ("A", "B") else "tie")
        elif entry["kind"] == "decoy":
            report["decoys"].append({"item": name, "preferred": preferred or "none"})
        else:
            bad = "B" if entry["good"] == "A" else "A"
            passed = preferred == entry["good"] and control_passed(entry["control"], entry["expect"], answers.get(bad, {}), answers.get(entry["good"], {}))
            control_results[(entry["source"], entry["control"])].append(passed)
    for task, results in sorted(orders.items()):
        if len(results) < 2:
            decision = "one order only"
        elif results[0] == results[1]:
            decision = results[0]
            report["wins"][decision] += 1
        else:
            decision = "no decision (the orders disagree)"
        report["tasks"][task] = {"orders": results, "decision": decision}
    for (source, kind), results in sorted(control_results.items()):
        report["controls"].append({"source": source, "control": kind, "passed": len(results) == 2 and all(results), "orders": len(results)})
    report["wins"], report["scores"] = dict(report["wins"]), {
        arm: {"mean": round(statistics.mean(values), 2), "n": len(values)} for arm, values in report["scores"].items()
    }
    report["position_bias"] = sum(1 for decoy in report["decoys"] if decoy["preferred"] in ("A", "B"))
    report["missed_controls"] = [c for c in report["controls"] if not c["passed"]]
    return report


def print_report(report: dict) -> None:
    print("| Task | Orders | Decision |")
    print("|---|---|---|")
    for task, row in report["tasks"].items():
        print(f"| {task} | {', '.join(row['orders'])} | {row['decision']} |")
    wins = ", ".join(f"{arm} {count}" for arm, count in sorted(report["wins"].items())) or "none"
    print(f"Wins in both orders: {wins}.")
    for arm, value in sorted(report["scores"].items()):
        print(f"Mean total of {arm}: {value['mean']} ({value['n']} judgments, level P).")
    if report["decoys"]:
        print(f"Position bias: {report['position_bias']} of {len(report['decoys'])} decoys got a preference.")
    for control in report["controls"]:
        state = "passed" if control["passed"] else "MISSED. Add a deterministic check of this defect to tasks.json."
        print(f"Control {control['control']} ({control['source']}): {state}")
    for problem in report["problems"]:
        print(f"Problem: {problem}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Blind pairs for the judge: both orders, decoys, and controls.")
    commands = parser.add_subparsers(dest="command", required=True)
    mk = commands.add_parser("make", help="make the blind items and the key")
    mk.add_argument("--arm", action="append", default=[], metavar="NAME=DIR", required=True)
    mk.add_argument("--out", type=Path, required=True)
    mk.add_argument("--key", type=Path, required=True)
    mk.add_argument("--decoys", type=int, default=2)
    mk.add_argument("--control", type=Path, action="append", default=[], metavar="GOOD_FILE")
    mk.add_argument("--seed", type=int, help="for tests only")
    ub = commands.add_parser("unblind", help="read the judgments and the key")
    ub.add_argument("blind", type=Path)
    ub.add_argument("--key", type=Path, required=True)
    ub.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        if args.command == "make":
            arms = []
            for value in args.arm:
                if "=" not in value:
                    raise UsageError(f"--arm {value}: use NAME=DIR")
                name, folder = value.split("=", 1)
                arms.append((name, Path(folder)))
            return make(arms, args.out, args.key, args.decoys, args.control, args.seed)
        report = unblind(args.blind, args.key)
    except UsageError as exc:
        print(f"blind.py: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_report(report)
    trusted = not report["problems"] and report["position_bias"] == 0 and not report["missed_controls"]
    return 0 if trusted else 1


if __name__ == "__main__":
    sys.exit(main())
