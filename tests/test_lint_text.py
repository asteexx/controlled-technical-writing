"""Tests for scripts/lint_text.py and the lexicons.

Run from the skill directory:
    python -m unittest discover -s tests -v
Only the Python standard library is necessary.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import lint_text  # noqa: E402
from ctw.config import CONFIG_NAME, DEFAULT_CONFIG  # noqa: E402
from ctw.files import exclude_rules, is_excluded  # noqa: E402
from ctw.lint.engine import Linter  # noqa: E402
from ctw.lint.lexicon import Lexicon  # noqa: E402
from ctw.lint.report import github_escape  # noqa: E402
from ctw.lint.report import Finding as LintFinding  # noqa: E402
from ctw.mermaid import count_links, link_pairs, longest_chain, sequence_participants  # noqa: E402

SAMPLES = Path(__file__).resolve().parent / "samples"
SKILL_FILES = [
    SKILL_DIR / "SKILL.md",
    *sorted((SKILL_DIR / "references").glob("*.md")),
    SKILL_DIR / "assets" / "review-checklist.md",
]
GENERATED = {"word-replacements.md", "slop-lexicon.md"}


def lint(text: str, mode: str = "standard", config: dict | None = None) -> list[LintFinding]:
    merged = dict(DEFAULT_CONFIG)
    merged.update(config or {})
    linter = Linter(Lexicon(merged), merged, mode)
    return linter.run(Path("test.md"), text)


def rules(findings: list[LintFinding], severity: str | None = None) -> set[str]:
    return {f.rule for f in findings if severity is None or f.severity == severity}


def errors(findings: list[LintFinding]) -> list[LintFinding]:
    return [f for f in findings if f.severity == "error"]


class SkillFilesTest(unittest.TestCase):
    def test_skill_files_have_no_errors(self) -> None:
        for path in SKILL_FILES:
            if path.name in GENERATED:
                continue
            with self.subTest(file=path.name):
                found = errors(lint(path.read_text(encoding="utf-8")))
                self.assertEqual([], [f"{f.line}: {f.rule} {f.message}" for f in found])

    def test_references_are_current(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts" / "build_references.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


class SampleTest(unittest.TestCase):
    def test_clean_sample_has_no_findings(self) -> None:
        found = lint((SAMPLES / "clean.md").read_text(encoding="utf-8"))
        self.assertEqual([], [f"{f.line}: {f.rule} {f.message} {f.match}" for f in found])

    def test_slop_sample_has_expected_rules(self) -> None:
        found = lint((SAMPLES / "slop.md").read_text(encoding="utf-8"))
        expected = {
            "SLP-01", "SLP-02", "SLP-03", "SLP-04", "SLP-06", "SLP-07", "SLP-08", "SLP-09", "SLP-10",
            "SLP-11", "SLP-12", "SLP-14", "SLP-15", "SLP-16", "SLP-17", "SLP-19",
            "VOC-01", "VOC-02", "VOC-08", "VOC-10", "VOC-13",
            "GRM-03", "GRM-04", "GRM-06", "GRM-10", "GRM-11",
            "SEN-01", "SEN-05", "SEN-07", "PUN-01", "PRO-01",
        }
        self.assertEqual(set(), expected - rules(found))
        self.assertGreaterEqual(len(errors(found)), 10)

    def test_wiki_page_has_no_findings(self) -> None:
        """Front matter, Mermaid diagrams, and links with any URL scheme (repo://) give no findings."""
        text = (SAMPLES / "wiki-page.md").read_text(encoding="utf-8")
        self.assertEqual([], [f"{f.line}: {f.rule} {f.message} {f.match}" for f in lint(text)])
        bare = "Read the slop list at repo://docs/robust/seamless/leverage.md before the review.\n"
        self.assertEqual([], [f.rule for f in lint(bare)])

    def test_strict_profile_finds_more(self) -> None:
        text = (SAMPLES / "slop.md").read_text(encoding="utf-8")
        standard = lint(text)
        strict = lint(text, config={"profile": "strict"})
        self.assertGreater(len(errors(strict)), len(errors(standard)))
        self.assertIn("GRM-01", rules(strict))
        self.assertIn("VOC-02", rules(strict))
        self.assertNotIn("GRM-01", rules(standard))


class ExamplesTest(unittest.TestCase):
    """The incorrect texts in references/examples.md give findings. The correct texts give no errors."""

    def setUp(self) -> None:
        self.text = (SKILL_DIR / "references" / "examples.md").read_text(encoding="utf-8")

    @staticmethod
    def unquote(block: str) -> str:
        return "\n".join(re.sub(r"^>\s?", "", line) for line in block.strip().splitlines())

    def test_incorrect_texts_give_findings(self) -> None:
        blocks = re.findall(r"Not:\s*<!-- ctw-ignore-start -->(.*?)<!-- ctw-ignore-end -->", self.text, re.S)
        self.assertGreaterEqual(len(blocks), 7)
        for number, block in enumerate(blocks, start=1):
            with self.subTest(example=number):
                self.assertGreaterEqual(len(lint(self.unquote(block))), 2)

    def test_correct_texts_give_no_errors(self) -> None:
        sections = re.split(r"^## ", self.text, flags=re.M)[1:]
        for section in sections:
            title = section.splitlines()[0]
            match = re.search(r"\nWrite[^\n]*:\n\n(.*?)\n\nRules:", section, re.S)
            self.assertIsNotNone(match, title)
            block = match.group(1).replace("<!-- ctw-ignore-start -->", "").replace("<!-- ctw-ignore-end -->", "")
            mode = "specification" if "specification" in title.lower() else "standard"
            with self.subTest(example=title):
                found = errors(lint(self.unquote(block), mode=mode))
                self.assertEqual([], [f"{f.rule} {f.message} {f.match}" for f in found])


class SentenceTest(unittest.TestCase):
    def test_word_count_conventions(self) -> None:
        text = "Make sure that `max_connections` in `postgresql.conf` is more than 100 (the default is 100).\n"
        self.assertNotIn("SEN-01", rules(lint(text)))

    def test_instruction_limit(self) -> None:
        words = " ".join(["word"] * 23)
        self.assertIn("SEN-01", rules(lint(f"Install the {words} package.\n")))
        self.assertNotIn("SEN-01", rules(lint(f"The {words} package works.\n")))
        short = " ".join(["word"] * 18)
        self.assertNotIn("SEN-01", rules(lint(f"Install the {short} package.\n")))
        self.assertIn("SEN-01", rules(lint(f"Install the {short} package.\n", config={"profile": "strict"})))

    def test_information_limit(self) -> None:
        self.assertIn("SEN-01", rules(lint("The " + " ".join(["part"] * 30) + " works.\n")))
        self.assertNotIn("SEN-01", rules(lint("The " + " ".join(["part"] * 25) + " works.\n")))
        strict = {"profile": "strict"}
        self.assertIn("SEN-01", rules(lint("The " + " ".join(["part"] * 25) + " works.\n", config=strict)))

    def test_paragraph_limit_is_6_sentences(self) -> None:
        self.assertIn("PAR-03", rules(lint("The cache works. " * 7 + "\n")))
        self.assertNotIn("PAR-03", rules(lint("The cache works. " * 6 + "\n")))

    def test_condition_after_command(self) -> None:
        self.assertIn("PRO-02", rules(lint("Run the migration if the schema changed.\n")))
        self.assertNotIn("PRO-02", rules(lint("If the schema changed, run the migration.\n")))

    def test_two_actions_in_one_instruction(self) -> None:
        self.assertIn("SEN-02", rules(lint("Stop the service and delete the cache.\n")))
        self.assertNotIn("SEN-02", rules(lint("If the build fails, open the log.\n")))
        self.assertNotIn("SEN-02", rules(lint("In the vault, at the path `secret/app`, set the new key.\n")))

    def test_numbered_list_after_a_notice(self) -> None:
        text = (
            "Do these steps:\n\n1. Stop the service.\n2. Back up the database.\n\n"
            "**WARNING:** The next step deletes all data.\n\n3. Run the reset command.\n"
        )
        self.assertEqual(set(), rules(lint(text)) & {"SLP-20", "LST-02"})

    def test_http_methods_are_not_abbreviations(self) -> None:
        self.assertNotIn("VOC-10", rules(lint("The service retries GET, PUT, and DELETE requests.\n")))


class MarkdownTest(unittest.TestCase):
    def test_code_comments_and_ignore_blocks_are_not_checked(self) -> None:
        text = (
            "The tool has one option.\n\n"
            "```\nutilize(); // e.g. don't\n```\n\n"
            "Use `utilize` in code.\n\n"
            "<!-- don't utilize this! -->\n\n"
            "<!-- ctw-ignore-start -->\nWe leverage seamless synergy!\n<!-- ctw-ignore-end -->\n"
        )
        self.assertEqual([], [f"{f.rule} {f.match}" for f in lint(text)])

    def test_quoted_text_and_bold_labels_are_not_word_checked(self) -> None:
        text = 'Do not write "robust" or "leverage". Click **Unlock**.\n'
        self.assertEqual(set(), rules(lint(text)) & {"SLP-01", "SLP-02"})

    def test_technical_terms_are_correct(self) -> None:
        text = "Store the API key in the vault. The test harness uses robust regression. The system is highly available.\n"
        self.assertEqual(set(), rules(lint(text)) & {"SLP-01", "SLP-02", "SLP-04", "VOC-02"})

    def test_footnotes(self) -> None:
        self.assertIn("REF-02", rules(lint("The job failed.[^1]\n")))
        self.assertIn("REF-02", rules(lint("The job failed.\n\n[^2]: `log.txt`, line 4.\n")))
        self.assertNotIn("REF-02", rules(lint("> The job failed.[^1]\n>\n> [^1]: `log.txt`, line 4.\n")))

    def test_headings(self) -> None:
        found = lint("# Title\n\n### Skipped Level Here\n\nText.\n\n# Second title\n\n## What is it?\n\nText.\n")
        messages = " ".join(f.message for f in found)
        self.assertIn("level 3 after level 1", messages)
        self.assertIn("More than one level-1 heading", messages)
        self.assertIn("Question as a heading", messages)
        self.assertIn("title case", messages)

    def test_lists(self) -> None:
        found = lint("The archive contains these files:\n\n- The binary,\n- The license\n")
        self.assertIn("LST-03", rules(found))
        self.assertIn("SLP-20", rules(lint("The archive contains one file:\n\n- The binary\n")))
        self.assertIn("SLP-20", rules(lint("The cache has two parts:\n\n- **Speed:** fast\n- **Size:** small\n")))

    def test_bold_and_emoji(self) -> None:
        self.assertIn("SLP-19", rules(lint("Run the script **before** you deploy.\n")))
        self.assertNotIn("SLP-19", rules(lint("Click **Save**. Then select the **Export** tab.\n")))
        self.assertIn("SLP-19", rules(lint("The release is ready \U0001F680.\n"), "error"))

    def test_overlapping_matches_are_reported_once(self) -> None:
        found = [f for f in lint("It is important to note that the cache expires.\n") if f.rule == "SLP-06"]
        self.assertEqual(1, len(found))


class VocabularyTest(unittest.TestCase):
    def test_relaxed_rules_in_standard_profile(self) -> None:
        text = "The job has failed. Don't restart it, e.g. during a backup. Find out why.\n"
        standard = lint(text)
        strict = lint(text, config={"profile": "strict"})
        self.assertEqual([], errors(standard))
        self.assertEqual({"SEN-05", "VOC-13"}, rules(standard))
        self.assertTrue({"GRM-01", "GRM-07", "SEN-05", "VOC-13"} <= rules(strict))
        self.assertTrue({"SEN-05", "VOC-13"} <= rules(strict, "error"))

    def test_pronoun_of_a_named_person(self) -> None:
        """VOC-12 does not report the pronoun of a named character."""
        def pronouns(text: str) -> list[str]:
            return [f.match for f in lint(text) if f.rule == "VOC-12"]

        self.assertEqual(["he"], pronouns("The user opens the file. Then he clicks Save.\n"))
        self.assertEqual(["he"], pronouns("When an engineer is on call, he checks the queue.\n"))
        self.assertEqual(["He"], pronouns("He must restart the service.\n"))
        named = "Leonard is a physicist. He lives with Sheldon. Penny likes Leonard. His crush on Penny is constant.\n"
        self.assertEqual([], pronouns(named))
        self.assertEqual([], pronouns("| Name | Change |\n|---|---|\n| Leonard | He is more direct. |\n\nPenny meets Leonard.\n"))
        self.assertEqual([], pronouns("## Leonard\n\nAt the start, he is shy.\n\nPenny meets Leonard.\n"))
        self.assertEqual(["he"], pronouns("## Leonard\n\nLeonard helps the user. Then he logs in.\n"))
        # A word that the document also writes with a small letter is not a name.
        self.assertEqual(["he"], pronouns("Restart the service. If the restart fails, he calls the vendor.\n"))

    def test_abbreviations(self) -> None:
        self.assertIn("VOC-10", rules(lint("The TTL is 300 s.\n")))
        self.assertNotIn("VOC-10", rules(lint("The time to live (TTL) is 300 s. The TTL applies to each entry.\n")))
        self.assertNotIn("VOC-10", rules(lint("The API returns JSON over HTTPS.\n")))
        strict = {"permitted_abbreviations": ["API"]}
        self.assertIn("VOC-10", rules(lint("The API returns JSON.\n", config=strict), "error"))

    def test_spelling_variant(self) -> None:
        self.assertIn("VOC-09", rules(lint("Change the colour of the label.\n")))
        self.assertNotIn("VOC-09", rules(lint("Change the color of the label.\n")))
        uk = {"variant": "en-GB"}
        self.assertIn("VOC-09", rules(lint("Change the color of the label.\n", config=uk)))
        self.assertNotIn("VOC-09", rules(lint("Change the colour of the label.\n", config=uk)))

    def test_inflected_forms(self) -> None:
        self.assertIn("VOC-01", rules(lint("The script utilizes the cache.\n")))
        self.assertIn("VOC-01", rules(lint("The team utilized the cache.\n")))

    def test_project_configuration(self) -> None:
        config = {
            "forbidden_synonyms": {"worker": ["job runner"]},
            "identifier_pattern": r"\bINC-\d+\b",
            "lists": [
                {
                    "id": "project_words",
                    "title": "Project words",
                    "rule": "VOC-01",
                    "description": "Project list.",
                    "severity": "error",
                    "entries": [{"term": "widget", "replace": ["component"], "source": ["OWN"]}],
                }
            ],
        }
        found = lint("The job runner starts the widget. INC-42 caused the outage.\n", config=config)
        self.assertIn("VOC-03", rules(found))
        self.assertIn("VOC-15", rules(found))
        self.assertIn("VOC-01", rules(found, "error"))
        self.assertNotIn("VOC-15", rules(lint("The outage (INC-42) stopped orders.\n", config=config)))


class ModeTest(unittest.TestCase):
    def test_standard_mode(self) -> None:
        found = lint("Clients SHOULD retry the request. The server may return an error.\n")
        self.assertIn("TXT-03", rules(found))
        self.assertIn("GRM-08", rules(found))

    def test_specification_mode(self) -> None:
        found = lint("A client SHOULD retry the request. The server MAY return status 503.\n", mode="specification")
        self.assertEqual(set(), rules(found) & {"TXT-03", "GRM-08"})
        self.assertIn("TXT-03", rules(lint("The server may return status 503.\n", mode="specification")))

    def test_mode_marker_in_file(self) -> None:
        text = "<!-- ctw-mode: specification -->\n\nA client SHOULD retry the request.\n"
        merged = dict(DEFAULT_CONFIG)
        linter = Linter(Lexicon(merged), merged, "standard")
        self.assertNotIn("TXT-03", rules(linter.run(Path("spec.md"), text)))


class MermaidTest(unittest.TestCase):
    """The diagram check (AID-08)."""

    BROKEN = {
        "unknown type": "flowchat LR\n    A --> B",
        "bracket not closed": "flowchart LR\n    A[Start --> B",
        "parentheses in a label": "flowchart LR\n    A[Start (now)] --> B[End]",
        "quotation mark in a label": "flowchart LR\n    A[Say \"hi\"] --> B",
        "subgraph without end": "flowchart LR\n    subgraph One\n    A --> B",
    }

    @staticmethod
    def diagram(body: str, quote: str = "") -> str:
        lines = ["```mermaid", *body.split("\n"), "```"]
        return "The diagram shows the flow.\n\n" + "\n".join(quote + line for line in lines) + "\n"

    @staticmethod
    def aid(findings: list[LintFinding], severity: str | None = None) -> list[LintFinding]:
        return [f for f in findings if f.rule == "AID-08" and (severity is None or f.severity == severity)]

    def test_examples_in_the_references_give_no_findings(self) -> None:
        for name in ("reader-aids.md", "examples.md"):
            with self.subTest(file=name):
                text = (SKILL_DIR / "references" / name).read_text(encoding="utf-8")
                self.assertIn("```mermaid", text)
                self.assertEqual([], [f"{f.line}: {f.message}" for f in self.aid(lint(text))])

    def test_each_broken_diagram_gives_one_error(self) -> None:
        total = 0
        for name, body in self.BROKEN.items():
            with self.subTest(diagram=name):
                found = self.aid(lint(self.diagram(body)), "error")
                self.assertEqual(1, len(found), [f.message for f in found])
                total += len(found)
        self.assertEqual(5, total)

    def test_correct_syntax_gives_no_findings(self) -> None:
        body = (
            "flowchart TD\n"
            "    A[\"Start (step 1)\"] --> B{Ready?}\n"
            "    B -- Yes --> C((Done))\n"
            "    B -->|No (later)| D>Wait]\n"
            "    subgraph S [Storage]\n"
            "      D --> E[(Database)]\n"
            "    end\n"
            "    A:::hot --> E\n"
            "    classDef hot fill:#f96\n"
            "    F & G --> H[/Input/] --> I{{Check}}"
        )
        self.assertEqual([], [f.message for f in self.aid(lint(self.diagram(body)))])
        self.assertEqual([], self.aid(lint(self.diagram("sequenceDiagram\n    Alice->>Bob: Hello (Bob)"))))
        self.assertEqual([], self.aid(lint(self.diagram("stateDiagram-v2\n    state Busy {\n      [*] --> Work\n    }"))))

    def test_node_limit_is_a_warning(self) -> None:
        fifteen = "flowchart TD\n" + "\n".join(f"    N{i} --> N{i + 1}" for i in range(14))
        sixteen = fifteen + "\n    N14 --> N15"
        self.assertEqual([], self.aid(lint(self.diagram(fifteen))))
        found = self.aid(lint(self.diagram(sixteen)))
        self.assertEqual([("warning", "Flowchart has 16 nodes (maximum 15)")], [(f.severity, f.message) for f in found])

    def test_edge_label_limit(self) -> None:
        short = (
            "flowchart LR\n"
            "    A -->|\"adoptive father\"| B\n"
            "    A -->|leads a coup against| C\n"
            "    B -. \"killed\" .-> C\n"
            "    B <-->|sisters| C"
        )
        self.assertEqual([], self.aid(lint(self.diagram(short))))
        long_pipe = "flowchart LR\n    A -->|\"told that the children caused it\"| B"
        found = self.aid(lint(self.diagram(long_pipe)))
        self.assertEqual([("warning", "Edge label has 6 words (maximum 4)")], [(f.severity, f.message) for f in found])
        long_text = "flowchart LR\n    A -- passed a grenade on to --> B"
        found = self.aid(lint(self.diagram(long_text)))
        self.assertEqual(["Edge label has 5 words (maximum 4)"], [f.message for f in found])

    def test_references_in_a_diagram(self) -> None:
        body = (
            "flowchart LR\n"
            "    A -->|\"mother of, tense (F189)\"| B\n"
            "    A -->|killed F157| C\n"
            "    D[\"Vander (F154)\"] --> A\n"
            "    E[\"INC-1042\"] -->|runs on EC2| A"
        )
        found = self.aid(lint(self.diagram(body)))
        self.assertEqual(
            [("warning", "Diagram has 3 labels with a reference, for example \"mother of, tense (F189)\"")],
            [(f.severity, f.message) for f in found],
        )

    def test_links_for_each_node(self) -> None:
        dense = "flowchart TD\n" + "\n".join(f"    N{i} --> N{j}" for i in range(5) for j in range(i + 1, 5))
        found = self.aid(lint(self.diagram(dense)))
        self.assertEqual(["Flowchart has 10 links for 5 nodes (maximum 1.2 for each node)"], [f.message for f in found])
        star = "flowchart LR\n" + "\n".join(f"    C -->|knows| N{i}" for i in range(10))
        self.assertEqual([], self.aid(lint(self.diagram(star))))
        small = "flowchart LR\n    A --> B\n    B --> A\n    A --> C\n    C --> A"
        self.assertEqual([], self.aid(lint(self.diagram(small))))
        self.assertEqual(4, count_links("A & B --> C & D"))
        self.assertEqual(2, count_links("A --> B --> C"))
        self.assertEqual(1, count_links("A ~~~ B --> C"))
        self.assertEqual(1, count_links("A <--> B"))
        self.assertEqual(1, count_links("A -.-> B"))

    def test_chain_in_one_row(self) -> None:
        """A chain of 5 boxes from left to right is wider than the page."""
        four = "flowchart LR\n    A[\"E01: silent\"] --> B[E08] --> C[E13] --> D[E15]"
        self.assertEqual([], self.aid(lint(self.diagram(four))))
        five = four + "\n    D -.-> E[E17]"
        found = self.aid(lint(self.diagram(five)))
        self.assertEqual([("warning", "Flowchart LR has a chain of 5 boxes in one row (maximum 4)")], [(f.severity, f.message) for f in found])
        self.assertEqual([], self.aid(lint(self.diagram(five.replace("flowchart LR", "flowchart TD")))))
        self.assertEqual(1, len(self.aid(lint(self.diagram(five.replace("flowchart LR", "graph RL"))))))
        loop = "flowchart LR\n    A --> B --> C --> A\n    C --> D"
        self.assertEqual([], self.aid(lint(self.diagram(loop))))
        self.assertEqual(5, longest_chain(link_pairs("A & B --> C --> D --> E --> F")))
        self.assertEqual(2, longest_chain(link_pairs("A ~~~ B --> C")))
        self.assertEqual(0, longest_chain([]))

    def test_sequence_participants(self) -> None:
        six = "sequenceDiagram\n    participant A as Jayce, Viktor\n    actor B\n" + "\n".join(
            f"    B->>{name}: step" for name in ("C", "D", "E", "F")
        )
        self.assertEqual([], self.aid(lint(self.diagram(six))))
        seven = six + "\n    F-->>G: shot\n    Note over A,B: text"
        found = self.aid(lint(self.diagram(seven)))
        self.assertEqual(["Sequence diagram has 7 participants (maximum 6)"], [f.message for f in found])
        self.assertEqual({"A", "B"}, sequence_participants(["A->>+B: go", "B-)A: back", "Note over A: x"]))

    def test_other_checks(self) -> None:
        self.assertIn("direction", self.aid(lint(self.diagram("flowchart XY\n    A --> B")), "error")[0].message)
        self.assertEqual(1, len(self.aid(lint(self.diagram("flowchart LR\n    A --> B\n    end")), "error")))
        self.assertEqual(1, len(self.aid(lint(self.diagram("classDiagram\n    class Animal {\n      +int age")), "error")))
        self.assertEqual(1, len(self.aid(lint(self.diagram("")), "error")))
        colon = self.aid(lint(self.diagram("flowchart LR\n    A[Phase A: facts] --> B")))
        self.assertEqual(["warning"], [f.severity for f in colon])

    def test_diagram_in_a_quotation_and_ignored_diagram(self) -> None:
        self.assertEqual(1, len(self.aid(lint(self.diagram("flowchart LR\n    A[x (y)] --> B", quote="> ")), "error")))
        ignored = "<!-- ctw-ignore-start -->\n" + self.diagram("flowchat") + "<!-- ctw-ignore-end -->\n"
        self.assertEqual([], self.aid(lint(ignored)))

    def test_line_of_the_finding(self) -> None:
        found = self.aid(lint(self.diagram("flowchart LR\n    A --> B\n    C[Start (now)] --> D")))
        self.assertEqual([6], [f.line for f in found])

    def test_mmdc_option_without_mmdc(self) -> None:
        if shutil.which("mmdc"):
            self.skipTest("mmdc is installed")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagram.md"
            path.write_text(self.diagram("flowchart LR\n    A --> B"), encoding="utf-8")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(2, lint_text.main(["--mermaid", "mmdc", str(path)]))


def cli(*args: str, cwd: Path | None = None) -> tuple[int, str]:
    """Run the linter command line. Return the exit code and the output."""
    out = io.StringIO()
    old = Path.cwd()
    try:
        if cwd is not None:
            os.chdir(cwd)
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = lint_text.main(list(args))
    finally:
        os.chdir(old)
    return code, out.getvalue()


ERROR_SENTENCE = "We leverage the cache; it is fast.\n"


class ExcludeTest(unittest.TestCase):
    def excluded(self, path: str, patterns: list[str]) -> bool:
        return is_excluded(path, exclude_rules({"exclude": patterns}))

    def test_star(self) -> None:
        self.assertTrue(self.excluded("docs/notes.md", ["docs/*.md"]))
        self.assertFalse(self.excluded("docs/api/notes.md", ["docs/*.md"]))

    def test_double_star(self) -> None:
        self.assertTrue(self.excluded("vendor/a/b/c.md", ["vendor/**"]))
        self.assertTrue(self.excluded("docs/a/b/generated.md", ["docs/**/generated.md"]))
        self.assertTrue(self.excluded("docs/generated.md", ["docs/**/generated.md"]))

    def test_name_at_any_depth_and_directory(self) -> None:
        self.assertTrue(self.excluded("CHANGELOG.md", ["CHANGELOG.md"]))
        self.assertTrue(self.excluded("pkg/CHANGELOG.md", ["CHANGELOG.md"]))
        self.assertFalse(self.excluded("pkg/CHANGELOG.md", ["/CHANGELOG.md"]))
        self.assertTrue(self.excluded("vendor/x.md", ["vendor/"]))
        self.assertTrue(self.excluded("vendor/x.md", ["vendor"]))

    def test_negation(self) -> None:
        patterns = ["CHANGELOG.md", "vendor/**", "!vendor/our-notes.md"]
        self.assertTrue(self.excluded("vendor/readme.md", patterns))
        self.assertFalse(self.excluded("vendor/our-notes.md", patterns))
        self.assertFalse(self.excluded("docs/guide.md", patterns))

    def test_directory_run_with_exclude(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            (root / CONFIG_NAME).write_text(json.dumps({"exclude": ["vendor/**", "!vendor/own.md"]}), encoding="utf-8")
            for name in ("guide.md", "vendor/lib.md", "vendor/own.md", ".hidden/x.md", "notes.txt", "image.png"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(ERROR_SENTENCE, encoding="utf-8")
            code, text = cli(".", "--format", "json", cwd=root)
            data = json.loads(text)
            self.assertEqual(1, code)
            self.assertEqual(3, data["files"])
            self.assertEqual(1, data["excluded_files"])
            self.assertEqual({"guide.md", "notes.txt", "vendor/own.md"}, {f["file"] for f in data["findings"]})

    def test_bad_exclude_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "config.json"
            config.write_text(json.dumps({"exclude": "vendor/**"}), encoding="utf-8")
            self.assertEqual(2, cli("--config", str(config), str(SAMPLES / "clean.md"))[0])


class BaselineTest(unittest.TestCase):
    def test_new_error_gives_exactly_one_finding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = root / "guide.md"
            document.write_text("# Guide\n\n" + ERROR_SENTENCE + "\nUtilize the tool. Don't stop.\n", encoding="utf-8")
            code, text = cli("guide.md", "--write-baseline", "baseline.json", cwd=root)
            self.assertEqual(0, code)
            self.assertIn("Wrote", text)
            self.assertEqual(0, cli("guide.md", "--baseline", "baseline.json", cwd=root)[0])
            # Move the old text down, and add one sentence with one error.
            document.write_text(
                "# Guide\n\nThe tool has two parts.\n\nThe cache is fast; the index is small.\n\n"
                + ERROR_SENTENCE + "\nUtilize the tool. Don't stop.\n",
                encoding="utf-8",
            )
            code, text = cli("guide.md", "--baseline", "baseline.json", "--format", "json", cwd=root)
            data = json.loads(text)
            self.assertEqual(1, code)
            self.assertEqual([("PUN-01", 5)], [(f["rule"], f["line"]) for f in data["findings"]])
            self.assertGreater(data["hidden_by_baseline"], 0)

    def test_same_finding_twice_is_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = root / "guide.md"
            document.write_text(ERROR_SENTENCE, encoding="utf-8")
            cli("guide.md", "--write-baseline", "baseline.json", cwd=root)
            document.write_text(ERROR_SENTENCE + "\n" + ERROR_SENTENCE, encoding="utf-8")
            data = json.loads(cli("guide.md", "--baseline", "baseline.json", "--format", "json", cwd=root)[1])
            # The baseline has each finding one time. The second copy of the sentence gives each error again.
            self.assertEqual(["PUN-01", "SLP-02"], sorted(f["rule"] for f in data["findings"] if f["severity"] == "error"))

    def test_bad_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "baseline.json").write_text("[]", encoding="utf-8")
            self.assertEqual(2, cli(str(SAMPLES / "clean.md"), "--baseline", str(root / "baseline.json"))[0])
            self.assertEqual(2, cli(str(SAMPLES / "clean.md"), "--baseline", str(root / "missing.json"))[0])


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class ChangedSinceTest(unittest.TestCase):
    @staticmethod
    def git(root: Path, *args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            cwd=root, check=True, capture_output=True,
        )

    def test_only_changed_files_are_checked(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "-q", "-b", "main")
            (root / "old.md").write_text(ERROR_SENTENCE, encoding="utf-8")
            (root / "changed.md").write_text("The tool has two parts.\n", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-q", "-m", "first")
            self.git(root, "checkout", "-q", "-b", "feature")
            (root / "changed.md").write_text(ERROR_SENTENCE, encoding="utf-8")
            self.git(root, "commit", "-q", "-am", "change")
            (root / "docs").mkdir()
            (root / "docs" / "new.md").write_text(ERROR_SENTENCE, encoding="utf-8")
            (root / "script.py").write_text("x = 1\n", encoding="utf-8")
            data = json.loads(cli("--changed-since", "main", "--format", "json", cwd=root)[1])
            self.assertEqual({"changed.md", "docs/new.md"}, {f["file"] for f in data["findings"]})
            self.assertEqual(2, data["files"])
            limited = json.loads(cli("--changed-since", "main", "docs", "--format", "json", cwd=root)[1])
            self.assertEqual({"docs/new.md"}, {f["file"] for f in limited["findings"]})
            self.assertEqual(2, cli("--changed-since", "no-such-branch", cwd=root)[0])

    def test_without_git_repository(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(2, cli("--changed-since", "main", cwd=Path(directory))[0])

    def test_without_paths(self) -> None:
        self.assertEqual(2, cli()[0])


class GithubFormatTest(unittest.TestCase):
    def test_annotations(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "guide.md").write_text("The cache is fast.\n\n" + ERROR_SENTENCE + "\nThe cache is possibly slow.\n", encoding="utf-8")
            code, text = cli("guide.md", "--format", "github", cwd=root)
            self.assertEqual(1, code)
            lines = text.splitlines()
            self.assertIn("::error file=guide.md,line=3,col=", text)
            self.assertTrue(any(line.startswith("::warning file=guide.md,line=5,") for line in lines))
            self.assertTrue(all(line.startswith("::") for line in lines[:-1]))
            self.assertIn("title=PUN-01::Semicolon", text)

    def test_escaping(self) -> None:
        self.assertEqual("a%2C b%3A c%25%0A", github_escape("a, b: c%\n", True))
        self.assertEqual("a, b: c%25%0A", github_escape("a, b: c%\n"))


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args: str) -> int:
        with redirect_stdout(io.StringIO()):
            return lint_text.main(list(args))

    def test_exit_codes(self) -> None:
        self.assertEqual(0, self.run_cli(str(SAMPLES / "clean.md")))
        self.assertEqual(1, self.run_cli(str(SAMPLES / "slop.md")))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            lint_text.main(["--mode", "wrong", str(SAMPLES / "clean.md")])
        self.assertEqual(2, raised.exception.code)
        old_stderr = sys.stderr
        sys.stderr = io.StringIO()
        try:
            self.assertEqual(2, self.run_cli(str(SAMPLES / "missing.md")))
        finally:
            sys.stderr = old_stderr

    def test_json_output(self) -> None:
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            lint_text.main(["--format", "json", str(SAMPLES / "slop.md")])
        data = json.loads(buffer.getvalue())
        self.assertGreater(data["errors"], 0)
        self.assertTrue({"file", "line", "column", "severity", "rule", "message"} <= set(data["findings"][0]))

    def test_configuration_file_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            (root / CONFIG_NAME).write_text(json.dumps({"variant": "en-GB"}), encoding="utf-8")
            (root / "docs").mkdir()
            document = root / "docs" / "guide.md"
            document.write_text("Change the color of the label.\n", encoding="utf-8")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                lint_text.main([str(document)])
            self.assertIn("VOC-09", buffer.getvalue())

    def test_bad_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "bad.json"
            config.write_text(json.dumps({"unknown_key": 1}), encoding="utf-8")
            old_stderr = sys.stderr
            sys.stderr = io.StringIO()
            try:
                self.assertEqual(2, self.run_cli("--config", str(config), str(SAMPLES / "clean.md")))
            finally:
                sys.stderr = old_stderr


class OtherScriptTest(unittest.TestCase):
    def test_exclamation_mark_in_text_of_another_script(self) -> None:
        found = lint("# Sources\n\n| Key | Page |\n|---|---|\n| S05 | С Днем Прогресса! |\n\nThe release is ready!\n")
        marks = [f for f in found if f.rule == "SLP-11" and f.message == "Exclamation mark"]
        self.assertEqual([f.line for f in marks], [7])


PROBE_SLOP = "The tool leverages a robust and seamless design and delves into the data."


def gen02(text: str) -> list[LintFinding]:
    return [f for f in lint(text) if f.rule == "GEN-02"]


def slop_found(text: str) -> bool:
    return bool(rules(lint(text)) & {"SLP-01", "SLP-02"})


class UnclosedBlockTest(unittest.TestCase):
    """GEN-02: a block that is not closed must not hide the rest of the file without a finding."""

    def test_closed_fence_hides_only_the_code(self) -> None:
        text = f"# Probe\n\n```bash\nls\n```\n\n{PROBE_SLOP}\n"
        self.assertEqual(gen02(text), [])
        self.assertTrue(slop_found(text))

    def test_unclosed_fence_is_an_error(self) -> None:
        found = gen02(f"# Probe\n\n```bash\nls\n\n{PROBE_SLOP}\n")
        self.assertEqual([(f.severity, f.line) for f in found], [("error", 3)])
        self.assertIn("did not check the text after it", found[0].message)

    def test_unclosed_tilde_fence_in_a_list_item(self) -> None:
        found = gen02(f"# Probe\n\n1. Run the command:\n\n   ~~~\n   ls\n\n{PROBE_SLOP}\n")
        self.assertEqual([f.line for f in found], [5])

    def test_backtick_line_does_not_close_a_tilde_fence(self) -> None:
        self.assertEqual(len(gen02("# Probe\n\n~~~\n```\nls\n```\n\nText.\n")), 1)

    def test_closed_markers_hide_only_the_example(self) -> None:
        text = f"# Probe\n\n<!-- ctw-ignore-start -->\n\n{PROBE_SLOP}\n\n<!-- ctw-ignore-end -->\n\nText.\n"
        self.assertEqual(gen02(text), [])
        self.assertFalse(slop_found(text))
        after = f"# Probe\n\n<!-- ctw-ignore-start -->\n\nExample.\n\n<!-- ctw-ignore-end -->\n\n{PROBE_SLOP}\n"
        self.assertTrue(slop_found(after))

    def test_start_marker_without_end_marker_is_an_error(self) -> None:
        found = gen02(f"# Probe\n\n<!-- ctw-ignore-start -->\n\n{PROBE_SLOP}\n")
        self.assertEqual([(f.severity, f.line) for f in found], [("error", 3)])
        self.assertIn("ctw-ignore-end", found[0].message)

    def test_marker_in_inline_code_is_not_a_marker(self) -> None:
        text = f"# Probe\n\nPut `<!-- ctw-ignore-start -->` before an example.\n\n{PROBE_SLOP}\n"
        self.assertEqual(gen02(text), [])
        self.assertTrue(slop_found(text))
        closing = f"# Probe\n\n<!-- ctw-ignore-start -->\n\nThe end marker is `<!-- ctw-ignore-end -->`.\n\n{PROBE_SLOP}\n"
        self.assertEqual(len(gen02(closing)), 1)

    def test_marker_in_a_code_block_is_not_a_marker(self) -> None:
        text = f"# Probe\n\n```markdown\n<!-- ctw-ignore-start -->\n```\n\n{PROBE_SLOP}\n"
        self.assertEqual(gen02(text), [])
        self.assertTrue(slop_found(text))

    def test_mermaid_block_between_markers_is_not_checked(self) -> None:
        nodes = "\n".join(f"    N{i} --> N{i + 1}" for i in range(20))
        text = f"# Probe\n\n<!-- ctw-ignore-start -->\n\n```mermaid\nflowchart TD\n{nodes}\n```\n\n<!-- ctw-ignore-end -->\n"
        self.assertNotIn("AID-08", rules(lint(text)))

    def test_comments(self) -> None:
        self.assertFalse(slop_found(f"# Probe\n\n<!-- {PROBE_SLOP} -->\n\nText.\n"))
        text = f"# Probe\n\n<!-- a note\n\n{PROBE_SLOP}\n"
        self.assertEqual([f.severity for f in gen02(text)], ["warning"])
        self.assertTrue(slop_found(text))
        self.assertEqual(gen02("# Probe\n\nType `<!--` to start a comment.\n"), [])

    def test_unclosed_fence_gives_exit_code_1(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "probe.md"
            path.write_text("# Probe\n\n```bash\nls\n", encoding="utf-8")
            code, output = cli(str(path), "--format", "json")
        self.assertEqual(code, 1)
        self.assertIn('"GEN-02"', output)


def found(text: str) -> set[str]:
    return rules(lint(f"# Probe\n\n{text}\n"))


class WordListPrecisionTest(unittest.TestCase):
    """False findings and gaps of the word lists."""

    def test_contrast_needs_its_second_half(self) -> None:
        self.assertNotIn("SLP-08", found("Do not just delete the file. Archive it first."))
        self.assertNotIn("SLP-08", found("This option is not only for administrators."))
        self.assertNotIn("SLP-08", found("Do not just copy the file\n\nbut check it."))
        self.assertIn("SLP-08", found("The tool is not only fast but also cheap."))
        self.assertIn("SLP-08", found("This is not just a logging library. It is a complete observability platform."))
        self.assertIn("SLP-08", found("This is not just a tool, it's a revolution."))
        self.assertIn("SLP-08", found("This is not only a cache - it is a database."))

    def test_contraction_form_keeps_both_findings(self) -> None:
        self.assertLessEqual({"SLP-08", "SEN-05"}, found("The library isn't just a cache, but a database."))

    def test_underscore_and_landscape(self) -> None:
        self.assertNotIn("SLP-02", found("A leading underscore marks a private name."))
        self.assertNotIn("SLP-02", found("Replace the spaces with underscores."))
        self.assertIn("SLP-02", found("This release underscores the focus on speed."))
        self.assertNotIn("SLP-02", found("Print the report as a landscape image."))
        self.assertIn("SLP-02", found("The vendor landscape changes each year."))

    def test_hyphen_or_space(self) -> None:
        self.assertIn("SLP-01", found("The cache is blazing fast."))
        self.assertIn("SLP-01", found("The cache is blazing-fast."))
        self.assertNotIn("SLP-01", found("The next generation of the protocol adds compression."))
        self.assertIn("SLP-01", found("The team built a next generation platform."))


class GstackWordsTest(unittest.TestCase):
    """Entries of the sources GST and UNS: each fires, and each exception stays quiet."""

    def test_new_entries_fire(self) -> None:
        cases = {
            "SLP-02": ["The project has a vibrant community.", "This module is load-bearing for the release.",
                       "The queue is the bedrock of the design.", "The API surface is small.", "The north star of the team is speed.",
                       "The locus of the change is the parser.", "We evacuate the data to the new disk."],
            "SLP-04": ["The change is significant.", "The change is fundamental for the team."],
            "SLP-06": ["Here's the kicker: the cache is empty.", "The bottom line is that we save time."],
            "VOC-01": ["The tool can enhance the logs."],
        }
        for rule, texts in cases.items():
            for text in texts:
                with self.subTest(text=text):
                    self.assertIn(rule, found(text))

    def test_technical_meanings_are_permitted(self) -> None:
        for text in ("The load-bearing wall is old.", "The result is statistically significant.", "Keep three significant digits.",
                     "The fundamental frequency is 50 Hz.", "Use a silicon substrate.", "We use Amazon Bedrock for the models.",
                     "Evacuate the building at once.", "The bottom line of the table shows the total.",
                     "Install Sonatype Nexus 3 on the server.", "The model accepts the image modality."):
            with self.subTest(text=text):
                self.assertNotIn("SLP-02", found(text))
                self.assertNotIn("SLP-04", found(text))
                self.assertNotIn("SLP-06", found(text))

if __name__ == "__main__":
    unittest.main()
