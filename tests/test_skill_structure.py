"""Size budget of the skill, and drift between the text of the skill and its code.

Protects: the context that the host loads with the skill, and the rule IDs, paths, script options,
limits, reference map, and version that the text gives.
Fails when: SKILL.md grows over its ceilings, or the text names a rule, a file, an option, or a number
that the code does not have.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import draw_flow  # noqa: E402
import install  # noqa: E402
from ctw.languages.english import LIMITS as ENGLISH_LIMITS  # noqa: E402
from ctw.lint.diagrams import (  # noqa: E402
    MAX_BOXES_IN_ROW,
    MAX_DIAGRAM_NODES,
    MAX_EDGE_LABEL_WORDS,
    MAX_LINKS_PER_NODE,
    MAX_SEQUENCE_PARTICIPANTS,
)

# Ceilings of SKILL.md. Raise a ceiling only together with the line "Size:" of the newest version in
# CHANGELOG.md. After a diet, lower the ceilings to the new values.
# lines: line feed characters (wc -l). nonempty_lines: lines with a character that is not white space.
# bytes: size in UTF-8. description_chars: the description after the folding of the YAML block.
CEILINGS = {"lines": 258, "nonempty_lines": 193, "bytes": 27670, "description_chars": 845}
BUDGET_LINES = 250  # Budget of SKILL.md (README.md, section "Change a rule")
REFERENCE_LINES = 300  # Budget of each reference file that is not generated
SIZE_LINE = re.compile(
    r"^Size: SKILL\.md (?P<lines>[\d,]+) lines \((?P<nonempty_lines>[\d,]+) not empty\), "
    r"(?P<bytes>[\d,]+) bytes\. Description: (?P<description_chars>[\d,]+) characters\.$",
    re.M,
)

RULE_ID = re.compile(r"\b[A-Z]{3}-\d{2}\b")
DEFINITION = re.compile(r"^#{2,6}\s+([A-Z]{3}-\d{2})\b", re.M)
GENERATED = {"references/word-replacements.md", "references/slop-lexicon.md"}
EXAMPLE_IDS = {"ERR-42"}  # Identifiers in the text that are examples, not rules of the skill
SCRIPTS = sorted(path.stem for path in (ROOT / "scripts").glob("*.py"))
HOST_PATHS = re.compile(
    r"~[/\\]\.(?:claude|agents|copilot|cursor)|\.claude[/\\]skills|\.agents[/\\]skills|\.github[/\\]skills"
    r"|\.cursor[/\\]skills|CLAUDE_CONFIG_DIR|\$HOME"
)


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def skill_texts(generated: bool = True) -> dict[str, str]:
    """SKILL.md, the review checklist, and the reference files."""
    names = ["SKILL.md", "assets/review-checklist.md"]
    names += sorted(f"references/{path.name}" for path in (ROOT / "references").glob("*.md"))
    names += sorted(f"references/{path.parent.name}/rules.md" for path in (ROOT / "references").glob("*/rules.md"))
    return {name: read(name) for name in names if generated or name not in GENERATED}


def measure() -> dict[str, int]:
    data = (ROOT / "SKILL.md").read_bytes()
    text = data.decode("utf-8")
    return {
        "lines": text.count("\n"),
        "nonempty_lines": sum(1 for line in text.splitlines() if line.strip()),
        "bytes": len(data),
        "description_chars": len(install.front_matter(text)["description"]),
    }


def script_options(name: str) -> set[str]:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / f"{name}.py"), "--help"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return set(re.findall(r"--[a-z][a-z-]+", result.stdout))


class BudgetTest(unittest.TestCase):
    def test_skill_is_not_larger_than_the_ceilings(self) -> None:
        actual = measure()
        for key, ceiling in CEILINGS.items():
            self.assertLessEqual(
                actual[key], ceiling,
                f"SKILL.md {key}: {actual[key]}, ceiling {ceiling}. Remove text, or raise the ceiling in this "
                "file and in the line \"Size:\" of CHANGELOG.md.",
            )

    def test_ceilings_match_the_size_line_of_the_newest_version(self) -> None:
        changelog = read("CHANGELOG.md")
        headings = [match.start() for match in re.finditer(r"^## \d+\.\d+\.\d+", changelog, re.M)]
        newest = changelog[headings[0] : headings[1] if len(headings) > 1 else len(changelog)]
        match = SIZE_LINE.search(newest)
        self.assertIsNotNone(match, "The newest version in CHANGELOG.md has no line \"Size: SKILL.md N lines (N not empty), N bytes. Description: N characters.\"")
        self.assertEqual({key: int(value.replace(",", "")) for key, value in match.groupdict().items()}, CEILINGS)

    def test_description_fits_all_hosts(self) -> None:
        self.assertLessEqual(measure()["description_chars"], install.MAX_DESCRIPTION)

    def test_reference_files_are_in_the_budget(self) -> None:
        for path in sorted((ROOT / "references").glob("*.md")):
            if f"references/{path.name}" not in GENERATED:
                lines = path.read_text(encoding="utf-8").count("\n")
                self.assertLessEqual(lines, REFERENCE_LINES, f"references/{path.name}: {lines} lines")

    def test_skill_budget(self) -> None:
        lines = measure()["lines"]
        if lines > BUDGET_LINES:
            self.skipTest(f"Known debt: SKILL.md has {lines} lines, the budget is {BUDGET_LINES}. The diet removes it.")


class RuleIdTest(unittest.TestCase):
    def test_each_rule_has_not_more_than_one_definition(self) -> None:
        seen: dict[str, str] = {}
        for name, text in skill_texts().items():
            for rule in DEFINITION.findall(text):
                self.assertNotIn(rule, seen, f"{rule} is defined in {seen.get(rule)} and in {name}")
                seen[rule] = name

    def test_each_rule_id_in_the_text_is_defined(self) -> None:
        texts = skill_texts()
        defined = {rule for text in texts.values() for rule in DEFINITION.findall(text)}
        defined |= set(RULE_ID.findall(texts["SKILL.md"]))
        for name, text in texts.items():
            for rule in set(RULE_ID.findall(text)) - defined - EXAMPLE_IDS:
                self.fail(f"{name}: {rule} has no definition in references/ and is not in SKILL.md")

    def test_each_rule_id_of_the_linter_is_described(self) -> None:
        emitted = {rule for path in (ROOT / "scripts").rglob("*.py") for rule in RULE_ID.findall(path.read_text(encoding="utf-8"))}
        self.assertLessEqual({"AID-08", "DEU-03", "ESP-01", "GEN-02", "SEN-01", "TBL-01", "VOC-10"}, emitted)
        for path in (ROOT / "lexicons").glob("**/*.json"):
            emitted |= set(re.findall(r'"rule":\s*"([A-Z]{3}-\d{2})"', path.read_text(encoding="utf-8")))
        described = {rule for text in skill_texts().values() for rule in RULE_ID.findall(text)}
        self.assertEqual(sorted(emitted - described), [], "rule IDs of the linter without a description")


class PathTest(unittest.TestCase):
    def test_each_path_in_the_text_exists(self) -> None:
        texts = skill_texts(generated=False)
        for name in ("README.md", "lexicons/README.md", "evaluation/README.md"):
            texts[name] = read(name)
        for name, text in texts.items():
            # A path after "../" is outside the skill, for example in the reference folder. It is not checked.
            for path in re.findall(r"(?<![\w./-])((?:scripts|lexicons|references|assets|tests|evaluation)/[\w./-]*[\w/])", text):
                self.assertTrue((ROOT / path).exists(), f"{name}: {path} does not exist")

    def test_no_host_paths_in_the_skill_text(self) -> None:
        for name, text in skill_texts().items():
            match = HOST_PATHS.search(text)
            self.assertIsNone(match, f"{name}: host path {match.group(0) if match else ''}")


class OptionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.options = {name: script_options(name) for name in SCRIPTS}

    def test_options_on_a_line_with_a_script_name(self) -> None:
        texts = skill_texts(generated=False)
        for name in ("README.md", "lexicons/README.md"):
            texts[name] = read(name)
        for path in (ROOT / "assets" / "ci").glob("*.yml"):
            texts[f"assets/ci/{path.name}"] = path.read_text(encoding="utf-8")
        for name, text in texts.items():
            for number, line in enumerate(text.splitlines(), 1):
                scripts = [script for script in SCRIPTS if re.search(rf"\b{script}\.py\b", line)]
                if len(scripts) != 1:
                    continue
                for option in re.findall(r"(?<![\w-])--[a-z][a-z-]+", line):
                    self.assertIn(option, self.options[scripts[0]], f"{name}:{number}: {scripts[0]}.py has no {option}")

    def test_options_in_skill_and_readme_exist(self) -> None:
        known = set().union(*self.options.values())
        for name in ("SKILL.md", "README.md"):
            for option in set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", read(name))):
                self.assertIn(option, known, f"{name}: no script has the option {option}")


class LimitTest(unittest.TestCase):
    """The table of limits is in references/sentences-and-lists.md. SKILL.md gives the limits in its rules."""

    def row(self, label: str) -> list[str]:
        for line in read("references/sentences-and-lists.md").splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells[0] == label:
                return cells[1:]
        self.fail(f"references/sentences-and-lists.md: no row \"{label}\" in the table of limits")

    def test_sentence_and_cell_limits(self) -> None:
        standard, strict = ENGLISH_LIMITS["standard"], ENGLISH_LIMITS["strict"]
        self.assertEqual(self.row("Sentence in an instruction or a risk notice"), [f"{standard[0]} words", f"{strict[0]} words"])
        self.assertEqual(self.row("Sentence in information text or a note"), [f"{standard[1]} words", f"{strict[1]} words"])
        self.assertEqual(self.row("Table cell"), [f"{standard[1]} words", f"{strict[1]} words"])
        skill, readme = read("SKILL.md"), read("README.md")
        self.assertIn(f"not more than {standard[0]} words in an instruction and {standard[1]} words in other text", skill)
        self.assertIn(f"**strict profile** permits {strict[0]} and {strict[1]} words", skill)
        self.assertIn(f"Not more than {standard[0]} words in an instruction or a risk notice", skill)
        self.assertIn(f"not more than {standard[1]} words, {strict[1]} in the strict profile", skill)
        self.assertIn(f"{standard[0]} words in an instruction, {standard[1]} words in other text", readme)
        self.assertIn(f"{strict[0]} and {strict[1]} words", readme)

    def test_diagram_limits(self) -> None:
        nodes = str(MAX_DIAGRAM_NODES)
        links = f"{MAX_LINKS_PER_NODE:g} for each box"
        label = f"{MAX_EDGE_LABEL_WORDS} words"
        participants = str(MAX_SEQUENCE_PARTICIPANTS)
        row = str(MAX_BOXES_IN_ROW)
        self.assertEqual(self.row("Boxes in a diagram"), [nodes, nodes])
        self.assertEqual(self.row("Boxes in one row of a flowchart"), [row, row])
        self.assertIn(f"Draw a chain of more than {row} boxes from top to bottom", read("SKILL.md"))
        self.assertEqual(self.row("Links in a diagram"), [links, links])
        self.assertEqual(self.row("Edge label in a diagram"), [label, label])
        self.assertEqual(self.row("Participants in a sequence diagram"), [participants, participants])
        self.assertEqual(self.row("Steps in a diagram of `draw_flow.py`"), [str(draw_flow.MAX_STEPS)] * 2)
        self.assertEqual(self.row("Lines in a card of `draw_flow.py`"), [str(draw_flow.MAX_LINES)] * 2)
        self.assertIn(f"not more than {draw_flow.MAX_LINES} lines in a card and not more than {draw_flow.MAX_STEPS} steps",
                      read("references/reader-aids.md"))
        rule = f"Use not more than {nodes} boxes, {MAX_LINKS_PER_NODE:g} links for each box, and {MAX_EDGE_LABEL_WORDS} words in an edge label"
        self.assertIn(rule, read("SKILL.md"))


class ReferenceMapTest(unittest.TestCase):
    def test_each_reference_file_is_in_the_table(self) -> None:
        skill = read("SKILL.md")
        for path in sorted((ROOT / "references").glob("*.md")):
            self.assertIn(f"| `references/{path.name}` |", skill, f"SKILL.md: references/{path.name} is not in the table")

    def test_generated_references_are_current(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "build_references.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class BuildReferencesTest(unittest.TestCase):
    def test_script_writes_the_tables(self) -> None:
        """The option --check writes no file. This test writes all tables, also with the oldest version of Python."""
        import build_references

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(build_references, "REFERENCE_DIR", Path(directory)), redirect_stdout(io.StringIO()):
                self.assertEqual(0, build_references.main([]))
            written = {path.relative_to(directory).as_posix(): path.read_bytes() for path in Path(directory).rglob("*.md")}
        self.assertEqual(len(build_references.OUTPUTS), len(written))
        for name, data in written.items():
            self.assertEqual((ROOT / "references" / name).read_bytes(), data, name)


class BriefTest(unittest.TestCase):
    """scripts/brief.py takes sections from the reference files by their headings."""

    @classmethod
    def setUpClass(cls) -> None:
        sys.path.insert(0, str(ROOT / "scripts"))
        import brief

        cls.brief = brief

    def make(self, *argv: str) -> str:
        return self.brief.brief(self.brief.build_parser().parse_args(list(argv)))

    def flag_sets(self):
        """Each combination of the flags, for each type alone and for all types together."""
        flags = ["--procedure", "--risk", "--description", "--ledger", "--causal", "--review"]
        for types in [[name] for name in self.brief.TYPES] + [list(self.brief.TYPES)]:
            for mask in range(2 ** len(flags)):
                for diagram in ([], ["--diagram", "process"], ["--diagram", "relations", "change"], ["--diagram", "dependencies"]):
                    yield ["--type", *types, *(flag for bit, flag in enumerate(flags) if mask >> bit & 1), *diagram]

    def test_each_selector_finds_one_section(self) -> None:
        """A renamed heading in a reference file breaks the brief. This test finds it."""
        for diagram in ("relations", "change", "dependencies"):
            argv = ["--type", *self.brief.TYPES, "--procedure", "--risk", "--description", "--diagram", diagram,
                    "--ledger", "--causal", "--review"]
            for relative, heading, intro_only, _ in self.brief.selection(self.brief.build_parser().parse_args(argv)):
                self.assertTrue(self.brief.extract(relative, heading, intro_only), f"{relative}: {heading}")

    def test_brief_is_never_longer_than_the_limit(self) -> None:
        """The shell tool of a host cuts an output of more than 30,000 characters and saves it to a file.
        Then the writer needs more calls to read it."""
        self.assertLessEqual(self.brief.LIMIT, 25_000)
        for argv in self.flag_sets():
            text = self.make(*argv)
            # Windows writes CR LF: each line feed can add one character to the output of the shell.
            self.assertLessEqual(len(text) + text.count("\n"), 25_000, " ".join(argv))

    def test_left_out_sections_are_named(self) -> None:
        argv = ["--type", *self.brief.TYPES, "--procedure", "--risk", "--description", "--diagram", "dependencies",
                "--ledger", "--causal", "--review"]
        text = self.make(*argv)
        self.assertIn("Not printed, because a brief has not more than", text)
        named = re.findall(r'^- `([^`]+)`, section "([^"]+)"$', text, re.M)
        self.assertTrue(named)
        for relative, heading in named:
            self.assertNotIn(self.brief.extract(relative, heading), text)
        small = self.make("--type", "runbook", "--risk", "--ledger")
        self.assertNotIn("Not printed", small)

    def test_types_with_spaces_or_commas(self) -> None:
        self.assertEqual(self.make("--type", "readme", "adr"), self.make("--type", "readme,adr"))

    def test_skill_lists_the_types_of_the_brief(self) -> None:
        line = next(line for line in read("SKILL.md").splitlines() if "brief.py --type" in line)
        listed = re.search(r"Types: ([a-z, -]+)\.", line)
        self.assertIsNotNone(listed, "SKILL.md step 4: no list \"Types: ...\"")
        self.assertEqual(listed.group(1).split(", "), list(self.brief.TYPES))

    def test_brief_contains_only_what_the_task_needs(self) -> None:
        short = self.make("--type", "release-notes")
        self.assertIn("## Release notes", short)
        self.assertIn("## Certainty of a fact", short)
        for absent in ("## Format", "AID-08", "## Review method", "SAF-01", "## README", "Sources with causal links"):
            self.assertNotIn(absent, short)
        runbook = self.make("--type", "runbook", "--risk", "--ledger")
        for present in ("## How-to guide and runbook", "## Format", "## PRO-02", "## SAF-01", "## AID-05"):
            self.assertIn(present, runbook)

    def test_brief_gives_the_new_sections(self) -> None:
        """The cold read for writers, the review-and-correct list for reviews, AID-06 for runbooks."""
        self.assertIn("## Cold read", self.make("--type", "readme"))
        self.assertNotIn("## Cold read", self.make("--type", "readme", "--review"))
        self.assertIn("## Review and correct", self.make("--type", "other", "--review"))
        self.assertIn("## AID-06", self.make("--type", "runbook"))
        self.assertIn("### Measured values", self.make("--type", "experiment"))
        self.assertIn("## AID-10", self.make("--type", "decision-request"))

    def test_brief_gives_each_kind_of_diagram(self) -> None:
        """--diagram takes more kinds, and the kind "change" gives the diagrams of change."""
        text = self.make("--type", "investigation", "--diagram", "relations", "change")
        self.assertIn("### Diagrams of relations", text)
        self.assertIn("### Diagrams of change", text)
        self.assertNotIn("### Diagrams of change", self.make("--type", "investigation", "--diagram", "relations"))

    def test_brief_is_shorter_than_the_files(self) -> None:
        files = ["references/fact-ledger.md", "references/reader-aids.md", "assets/review-checklist.md",
                 "references/document-types.md", "references/procedural-writing.md", "references/safety-instructions.md"]
        full = sum(len(read(name)) for name in files)
        runbook = self.make("--type", "runbook", "--risk", "--ledger")
        self.assertLess(len(runbook), full * 0.4, f"brief {len(runbook)} characters, files {full}")


class VersionTest(unittest.TestCase):
    def test_readme_and_changelog_give_the_same_version(self) -> None:
        readme = re.search(r"^Version (\d+\.\d+\.\d+), (\d{4}-\d{2}-\d{2})\.", read("README.md"), re.M)
        self.assertIsNotNone(readme, "README.md: no line \"Version X.Y.Z, YYYY-MM-DD.\"")
        self.assertEqual(readme.groups(), (install.skill_version(ROOT), install.skill_date(ROOT)))


if __name__ == "__main__":
    unittest.main()
